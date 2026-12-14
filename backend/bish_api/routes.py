"""HTTP routes under /api/v1 (description.md §19)."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse

from bish_core import atlas as atlas_mod
from bish_core import coldchain
from bish_core.coldchain import Reading as CoreReading
from bish_core.domain import DataSource, Facility
from bish_core.ledger import EventType, StockEvent
from bish_core.redistribution import TransferProposal, default_road_time
from bish_core.sms_handler import Sender

from . import persistence, services
from .deps import (check_facility_scope, check_province_scope, client_ip, current_user, get_state, require,
                   to_naive_utc)
from .ratelimit import RateLimiter
from .schemas import (CaseIn, DemandIn, FacilityIn, FeedbackIn, LoginIn, RoleIn, SenderIn, SignupIn,
                      SmsSimulateIn, StockEventIn, TemperatureIn, TransferIn)
from .security import User, hash_password, make_token, verify_password
from .serializers import facility_json, locate_json, ms, transfer_json

router = APIRouter(prefix="/api/v1")
_public_limit: RateLimiter | None = None


def public_limit(request: Request, state=Depends(get_state)) -> None:
    global _public_limit
    if _public_limit is None or _public_limit.per_minute != state.settings.public_rate_per_min:
        _public_limit = RateLimiter(state.settings.public_rate_per_min)
    if not _public_limit.allow(client_ip(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Call 102 in an emergency.")


def _facility(state, fid: str) -> Facility:
    f = state.facilities.get(fid)
    if f is None:
        raise HTTPException(404, f"Unknown facility {fid!r}")
    return f


# ================================================================== auth

def _session(state, user: User) -> dict:
    return {"token": make_token(state.settings.secret, user.email, user.role, state.settings.token_ttl_minutes),
            "user": user.public()}


@router.post("/auth/login", tags=["auth"])
def login(body: LoginIn, state=Depends(get_state)):
    user = state.users.get(body.email.strip().lower())
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect.")
    return _session(state, user)


@router.post("/auth/signup", tags=["auth"], status_code=201)
def signup(body: SignupIn, state=Depends(get_state)):
    email = body.email.strip().lower()
    with state.lock:
        if email in state.users:
            raise HTTPException(409, "An account with this email already exists.")
        # New accounts are always read-only until an admin assigns a role (PATCH /users/{email}/role).
        # Self-signup must never grant officer powers, demo or not: use the seeded demo accounts for that.
        user = User(email, body.name.strip(), "viewer", hash_password(body.password))
        state.users[email] = user
        persistence.save(state)
    return _session(state, user)


@router.get("/auth/me", tags=["auth"])
def me(user: User | None = Depends(current_user)):
    if user is None:
        raise HTTPException(401, "Not signed in.")
    return user.public()


@router.patch("/users/{email}/role", tags=["admin"])
def set_role(email: str, body: RoleIn, state=Depends(get_state), _=Depends(require("admin"))):
    with state.lock:
        u = state.users.get(email.lower())
        if not u:
            raise HTTPException(404, "Unknown user")
        u.role, u.facility_id, u.province = body.role, body.facilityId, body.province
        persistence.save(state)
        return u.public()


# ================================================================== public

@router.get("/locator", tags=["public"], dependencies=[Depends(public_limit)])
def locator(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
            limit: int = Query(3, ge=1, le=10), neurotoxic: bool = False, state=Depends(get_state)):
    with state.lock:
        now = state.now()
        res = services.run_locator(state, lat, lon, now, neurotoxic)
        res.verified, res.unconfirmed = res.verified[:limit], res.unconfirmed[:limit]
        return locate_json(state, res, now)


@router.post("/locator/feedback", tags=["public"], status_code=202, dependencies=[Depends(public_limit)])
def locator_feedback(body: FeedbackIn, state=Depends(get_state)):
    """"They didn't have it": lowers the facility's reliability and should trigger a verification SMS."""
    with state.lock:
        f = _facility(state, body.facilityId)
        fb = state.feedback.setdefault(f.id, {"shown": 0, "didnt_have_it": 0})
        fb["didnt_have_it"] += 1
        phone = state.phone_for(f.id)
        if phone:
            state.notifier.notify(f"verify:{f.id}", [phone],
                                  "Bish: a patient reports no antivenom at your facility. Please send AV <count>.",
                                  state.now())
        persistence.save(state)
    return {"ok": True}


@router.get("/atlas", tags=["public"], dependencies=[Depends(public_limit)])
def atlas(metric: str = Query("incidence", pattern="^(incidence|mortality|cfr|priority)$"),
          state=Depends(get_state)):
    """Aggregate, public burden atlas over the last 12 months, with Getis-Ord Gi* hotspots."""
    if state.panel is None:
        raise HTTPException(503, "No district data loaded.")
    p = state.panel
    last = p["date"].max()
    recent = p[p["date"] > last - timedelta(days=365)]
    agg = recent.groupby("district").agg(bites=("bites", "sum"), deaths=("deaths", "sum"),
                                         population=("population", "last"), lat=("lat", "last"),
                                         lon=("lon", "last"), province=("province", "last")).reset_index()
    df = atlas_mod.rates(agg)
    with state.lock:
        now = state.now()
        stock = {d: sum(state.ledger.state(f.id, now).usable(state.catalog)
                        for f in state.facilities.values() if f.district_code == d) for d in df["district"]}
        nxt = (now.replace(day=1) + timedelta(days=32)).replace(day=1)
        need90 = {d: services.monthly_district_vials(state, d, nxt.year, nxt.month, "p90") * 3 for d in df["district"]}
        need50 = {d: services.monthly_district_vials(state, d, nxt.year, nxt.month, "p50") * 3 for d in df["district"]}
    df["usable"] = df["district"].map(stock)
    df["vials_p90"] = df["district"].map(need90)
    df["stock_coverage"] = atlas_mod.stock_coverage(df["usable"], df["district"].map(need50))
    df["priority"] = atlas_mod.priority_index(df)
    col = {"incidence": "incidence_per_100k", "mortality": "mortality_per_100k", "cfr": "cfr", "priority": "priority"}[metric]
    df = atlas_mod.hotspots(df, col)
    return {
        "metric": metric, "period_end": last.strftime("%Y-%m"),
        "dataSource": str(p["data_source"].iloc[-1]) if "data_source" in p else "real",
        "districts": [{
            "district": r.district, "province": r.province, "lat": r.lat, "lon": r.lon,
            "value": None if r[col] != r[col] else float(r[col]),
            "bites": int(r.bites), "deaths": int(r.deaths), "population": int(r.population),
            "hotspot": r.hotspot, "giZ": round(float(r.gi_z), 3),
        } for _, r in df.iterrows()],
        "note": "Reported counts undercount the true burden; see estimated true range in the dashboard.",
    }


# ================================================================== SMS

@router.post("/sms/inbound", tags=["sms"])
async def sms_inbound(request: Request, state=Depends(get_state)):
    """Gateway webhook. Accepts JSON {from, text, message_id} or form posts (From/Body/MessageSid)."""
    if request.headers.get("content-type", "").startswith("application/json"):
        data = await request.json()
    else:
        data = dict(await request.form())
    phone = data.get("from") or data.get("From")
    text = data.get("text") or data.get("Body")
    mid = data.get("message_id") or data.get("MessageSid")
    if not phone or not text:
        raise HTTPException(422, "from and text are required")
    with state.lock:
        return services.handle_sms(state, str(phone), str(text)[:480], state.now(), str(mid) if mid else None)


@router.post("/sms/simulate", tags=["sms"])
def sms_simulate(body: SmsSimulateIn, state=Depends(get_state), user=Depends(require("report_stock"))):
    """Demo only: send an SMS as a facility's registered phone."""
    if not state.settings.demo:
        raise HTTPException(404, "Simulator disabled outside demo mode.")
    with state.lock:
        _facility(state, body.facilityId)
        check_facility_scope(user, body.facilityId)
        phone = state.phone_for(body.facilityId) or f"+977-SIM-{body.facilityId}"
        state.senders.setdefault(phone, Sender(body.facilityId, f"{body.facilityId}-reporter"))
        return services.handle_sms(state, phone, body.text, state.now(), f"sim-{uuid.uuid4()}")["reply"]


@router.get("/sms/log", tags=["sms"])
def sms_log(state=Depends(get_state), _=Depends(require("read_dashboard"))):
    with state.lock:
        return [{**e, "at": ms(e["at"])} for e in list(state.sms_log)[:100]]


@router.get("/sms/outbox", tags=["sms"])
def sms_outbox(state=Depends(get_state), _=Depends(require("audit"))):
    return [{**m, "at": ms(m["at"])} for m in list(state.gateway.outbox)[:100]]


# ================================================================== facilities & stock

@router.get("/facilities", tags=["stock"])
def facilities(state=Depends(get_state), _=Depends(require("read_dashboard"))):
    with state.lock:
        now = state.now()
        return [facility_json(state, f, now) for f in state.facilities.values()]


@router.post("/facilities", tags=["admin"], status_code=201)
def create_facility(body: FacilityIn, state=Depends(get_state), _=Depends(require("admin"))):
    with state.lock:
        if body.id in state.facilities:
            raise HTTPException(409, "Facility id already exists")
        f = Facility(body.id, body.name, body.district, body.lat, body.lon, type=body.type, province=body.province,
                     cold_chain_2_8c=body.coldChain, has_ventilator=body.ventilator, has_dialysis=body.dialysis,
                     min_reserve_vials=body.minReserve, phone=body.phone)
        state.facilities[f.id] = f
        persistence.save(state)
        return facility_json(state, f, state.now())


@router.post("/senders", tags=["admin"], status_code=201)
def register_sender(body: SenderIn, state=Depends(get_state), _=Depends(require("admin"))):
    """Allow-list a phone number for SMS reporting at one facility (§17.1)."""
    with state.lock:
        _facility(state, body.facilityId)
        state.senders[body.phone] = Sender(body.facilityId, body.reporterId)
        persistence.save(state)
    return {"ok": True}


@router.get("/facilities/{fid}/stock", tags=["stock"])
def facility_stock(fid: str, state=Depends(get_state), _=Depends(require("read_dashboard"))):
    with state.lock:
        now = state.now()
        f = _facility(state, fid)
        out = facility_json(state, f, now)
        out["transfers"] = [transfer_json(t) for t in state.transfers.transfers.values()
                            if fid in (t.proposal.donor_id, t.proposal.receiver_id)]
        out["events"] = [{**e, "at": ms(e["at"])} for e in state.sms_log if e["facilityId"] == fid][:50]
        return out


@router.post("/stock/events", tags=["stock"], status_code=201)
def stock_event(body: StockEventIn, state=Depends(get_state), user=Depends(require("report_stock"))):
    with state.lock:
        f = _facility(state, body.facilityId)
        check_facility_scope(user, f.id)
        now = state.now()
        product = body.product or f.default_product
        if product not in state.catalog.products:
            raise HTTPException(422, f"Unknown product {product!r}")
        batch_id = body.batchId
        if body.lot:
            if body.type in ("receive", "transfer_in") and not body.expiry:
                raise HTTPException(422, "Receiving a lot requires its expiry date.")
            batch_id = state.catalog.batch_for(product, body.lot.upper(), body.expiry).id
        if batch_id and batch_id not in state.catalog.batches:
            raise HTTPException(404, f"Unknown batch {batch_id!r}")
        occurred = to_naive_utc(body.occurredAt) or now
        if occurred > now + timedelta(minutes=5):
            raise HTTPException(422, "occurredAt is in the future.")
        ev, created = state.ledger.record(StockEvent(
            f.id, EventType(body.type), body.qty, occurred, product_code=None if batch_id else product,
            batch_id=batch_id, channel="pwa", reported_by=user.email, idempotency_key=body.idempotencyKey,
            data_source=state.data_source))
        services.notify_stock_change(state, f.id, now)
        persistence.save(state)
        return {"seq": ev.seq, "created": created, "facility": facility_json(state, f, now)}


@router.post("/stock/events/{seq}/undo", tags=["stock"])
def undo_event(seq: int, state=Depends(get_state), user=Depends(require("report_stock"))):
    with state.lock:
        ev = state.ledger.get(seq)
        if ev is None or ev.type is EventType.UNDO:
            raise HTTPException(404, "Unknown event")
        check_facility_scope(user, ev.facility_id)
        now = state.now()
        if user.role != "national_admin" and (ev.reported_by != user.email or now - ev.occurred_at > timedelta(minutes=30)):
            raise HTTPException(403, "Only the reporter can undo, within 30 minutes.")
        if any(e.type is EventType.UNDO and e.ref_seq == seq for e in state.ledger.events()):
            raise HTTPException(409, "Already undone.")
        undo, _ = state.ledger.record(StockEvent(ev.facility_id, EventType.UNDO, 0, now, ref_seq=seq,
                                                 reported_by=user.email, channel="pwa",
                                                 data_source=state.data_source))
        persistence.save(state)
        return {"seq": undo.seq, "undone": seq}


@router.post("/temperature", tags=["stock"])
def temperature(body: TemperatureIn, state=Depends(get_state), user=Depends(require("report_stock"))):
    with state.lock:
        f = _facility(state, body.facilityId)
        check_facility_scope(user, f.id)
        now = state.now()
        readings = [CoreReading(to_naive_utc(r.at), r.tempC) for r in body.readings]
        breaches, events = coldchain.handle_logger(state.ledger, f.id, readings, now, state.data_source)
        if breaches:
            phone = state.phone_for(f.id)
            state.notifier.notify(f"cold:{f.id}", [p for p in [phone] if p],
                                  f"Bish: cold-chain breach at {f.name}. {sum(e.qty for e in events)} vials quarantined.", now)
        persistence.save(state)
        return {"breaches": [{"formulation": b.formulation.value, "start": ms(b.start), "end": ms(b.end),
                              "minC": b.min_c, "maxC": b.max_c, "frozen": b.frozen} for b in breaches],
                "quarantined": sum(e.qty for e in events)}


@router.post("/cases", tags=["stock"], status_code=201)
def create_case(body: CaseIn, state=Depends(get_state), user=Depends(require("report_stock"))):
    """Anonymous case record; doses auto-deduct stock (§15). Never stores names or phone numbers."""
    with state.lock:
        f = _facility(state, body.facilityId)
        check_facility_scope(user, f.id)
        now = state.now()
        case_id = str(uuid.uuid4())
        for i, d in enumerate(body.doses):
            if d.batchId and d.batchId not in state.catalog.batches:
                raise HTTPException(404, f"Unknown batch {d.batchId!r}")
            state.ledger.record(StockEvent(
                f.id, EventType.USE, d.vials, now, product_code=None if d.batchId else (d.product or f.default_product),
                batch_id=d.batchId, channel="pwa", reported_by=user.email,
                idempotency_key=f"case:{case_id}:{i}", data_source=state.data_source))
        bite, arrival = to_naive_utc(body.biteTime), to_naive_utc(body.arrivalTime)
        state.cases.append({
            "id": case_id, "facilityId": f.id, "district": f.district_code, "syndrome": body.syndrome,
            "severity": body.severity, "outcome": body.outcome, "ventilator": body.ventilator,
            "dialysis": body.dialysis, "vials": sum(d.vials for d in body.doses),
            "adverseReaction": any(d.adverseReaction for d in body.doses),
            "biteToArrivalMin": round((arrival - bite).total_seconds() / 60) if bite and arrival else None,
            "recordedAt": now.isoformat(),
        })
        services.notify_stock_change(state, f.id, now)
        persistence.save(state)
        return {"id": case_id}


@router.get("/audit/batch/{batch_id}", tags=["admin"])
def audit_batch(batch_id: str, state=Depends(get_state), _=Depends(require("audit"))):
    with state.lock:
        b = state.catalog.batches.get(batch_id)
        if b is None:
            raise HTTPException(404, "Unknown batch")
        events = [e for e in state.ledger.events() if e.batch_id == batch_id]
        undone = {e.ref_seq for e in state.ledger.events() if e.type is EventType.UNDO}
        return {
            "batch": {"id": b.id, "product": b.product_code, "lot": b.lot_number, "expiresAt": ms(b.expiry_date)},
            "events": [{"seq": e.seq, "facilityId": e.facility_id, "type": e.type.value, "qty": e.qty,
                        "at": ms(e.occurred_at), "channel": e.channel, "by": e.reported_by,
                        "undone": e.seq in undone, "dataSource": e.data_source.value} for e in events],
            "transfers": [transfer_json(t) for t in state.transfers.transfers.values()
                          if t.proposal.batch_id == batch_id],
        }


# ================================================================== transfers & redistribution

ACTIONS = {
    "approve": "approve", "approved": "approve", "dispatch": "dispatch", "dispatched": "dispatch",
    "receive": "receive", "received": "receive", "cancel": "cancel", "cancelled": "cancel",
    "fail": "fail", "failed": "fail", "replan": "replan", "proposed": "replan",
}


@router.get("/transfers", tags=["transfers"])
def list_transfers(state=Depends(get_state), _=Depends(require("read_dashboard"))):
    with state.lock:
        return [transfer_json(t) for t in sorted(state.transfers.transfers.values(), key=lambda t: -t.id)]


@router.post("/transfers", tags=["transfers"], status_code=201)
def propose_transfer(body: TransferIn, state=Depends(get_state), user=Depends(require("manage_transfers"))):
    with state.lock:
        donor, recv = _facility(state, body.donorId), _facility(state, body.receiverId)
        check_province_scope(user, donor.province)
        if body.product not in state.catalog.products:
            raise HTTPException(422, "Unknown product")
        if not recv.can_store(state.catalog.products[body.product]):
            raise HTTPException(422, f"{recv.name} cannot keep liquid antivenom at 2–8 °C.")
        now = state.now()
        batch_id, expiry = body.batchId, None
        if batch_id is None:  # pick FEFO
            rows = state.ledger.state(donor.id, now).usable_batches(state.catalog, body.product)
            if not rows:
                raise HTTPException(409, "Donor has no usable stock of that product.")
            batch_id, expiry = rows[0][0].id, rows[0][0].expiry_date
        elif batch_id in state.catalog.batches:
            expiry = state.catalog.batches[batch_id].expiry_date
        p = TransferProposal(donor.id, recv.id, body.product, body.qty, round(default_road_time(donor, recv), 1),
                             "manual", batch_id, expiry, f"{uuid.uuid4().int % 9000 + 1000}")
        t = state.transfers.propose(p, now, user.email)
        persistence.save(state)
        return transfer_json(t)


@router.post("/transfers/{tid}/{action}", tags=["transfers"])
def transfer_action(tid: int, action: str, state=Depends(get_state), user=Depends(require("manage_transfers"))):
    verb = ACTIONS.get(action)
    if verb is None:
        raise HTTPException(404, f"Unknown action {action!r}")
    with state.lock:
        t = state.transfers.transfers.get(tid)
        if t is None:
            raise HTTPException(404, "Unknown transfer")
        donor = state.facilities[t.proposal.donor_id]
        check_province_scope(user, donor.province)
        if user.role == "facility_incharge":
            own = t.proposal.receiver_id if verb == "receive" else t.proposal.donor_id
            check_facility_scope(user, own)
        now = state.now()
        if verb == "replan":
            state.transfers.transfers[tid]._move(type(t.status)("proposed"), now, user.email)
        else:
            getattr(state.transfers, verb)(tid, now, user.email)
        if verb == "approve":
            phone = state.phone_for(donor.id)
            if phone:
                from bish_core.redistribution import donor_sms
                state.gateway.send(phone, donor_sms(t.proposal, state.facilities[t.proposal.receiver_id].name), now)
        persistence.save(state)
        return transfer_json(t)


@router.post("/redistribution/plan", tags=["transfers"])
def run_plan(state=Depends(get_state), user=Depends(require("plan"))):
    """Run emergency + expiry-prevention engines and add new proposals to the inbox. Returns how many were added."""
    with state.lock:
        return services.generate_plan(state, state.now(), user.email)


@router.get("/redistribution/plan", tags=["transfers"])
def preview_plan(mode: str = Query("pre_season", pattern="^(pre_season)$"), province: str | None = None,
                 months: int = Query(4, ge=1, le=12), product: str = "PSV",
                 state=Depends(get_state), user=Depends(require("plan"))):
    """Pre-season min-cost-flow plan at P90 demand (preview; nothing is proposed)."""
    check_province_scope(user, province)
    with state.lock:
        if product not in state.catalog.products:
            raise HTTPException(422, "Unknown product")
        return services.pre_season(state, state.now(), province, months, product)


# ================================================================== insights

@router.get("/alerts", tags=["insights"])
def alerts(state=Depends(get_state), _=Depends(require("read_dashboard"))):
    with state.lock:
        return services.alerts(state, state.now())


@router.get("/expiry/risks", tags=["insights"])
def expiry_risks(state=Depends(get_state), _=Depends(require("read_dashboard"))):
    with state.lock:
        return services.expiry_risks(state, state.now())


@router.get("/data-quality", tags=["insights"])
def data_quality(state=Depends(get_state), _=Depends(require("read_dashboard"))):
    with state.lock:
        return services.data_quality(state, state.now())


@router.get("/forecast", tags=["insights"])
def forecast(district: str | None = None, state=Depends(get_state), _=Depends(require("read_forecast"))):
    fs = state.forecast
    if fs.payload is None:
        msg = {"running": "Forecast is being computed (about a minute). Try again shortly.",
               "idle": "Forecast has not run yet.", }.get(fs.status, fs.error or "Forecast unavailable.")
        return JSONResponse({"detail": msg, "status": fs.status}, status_code=503)
    with state.lock:
        now = state.now()
        payload = dict(fs.payload)
        if district:
            payload["districts"] = [d for d in payload["districts"] if d["name"] == district]
        payload["demand"] = dict(state.demand)
        payload["facilities"] = [facility_json(state, f, now, include_batches=False) for f in state.facilities.values()]
        payload["computedAt"] = ms(fs.computed_at)
        payload["dataSource"] = "modelled"
        return payload


@router.post("/forecast/demand-params", tags=["insights"])
def demand_params(body: DemandIn, state=Depends(get_state), _=Depends(require("plan"))):
    with state.lock:
        if body.pEnvenomed is not None:
            state.demand["pEnvenomed"] = body.pEnvenomed
        if body.vialsPerCase is not None:
            state.demand["vialsPerCase"] = body.vialsPerCase
        persistence.save(state)
        return state.demand


@router.post("/forecast/refresh", tags=["insights"], status_code=202)
def refresh_forecast(state=Depends(get_state), _=Depends(require("admin"))):
    from .forecast_service import start_background
    if state.forecast.status == "running":
        return {"status": "running"}
    start_background(state)
    return {"status": "started"}
