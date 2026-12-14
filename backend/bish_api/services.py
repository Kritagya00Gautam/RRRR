"""Use-cases that combine several bish_core modules. Callers hold ``state.lock``."""

from __future__ import annotations

import calendar
import math
from datetime import date, datetime, timedelta

from bish_core import expiry, redistribution, trust
from bish_core.domain import STALE_HOURS, hours_since
from bish_core.locator import locate
from bish_core.redistribution import SeasonNeed

from . import persistence
from .serializers import facility_brief, risk_json, stock_status

SEVERITY_RANK = {"urgent": 0, "high": 1, "medium": 2}


# ------------------------------------------------------------------ demand

def _stocking(state, district: str) -> list:
    return [f for f in state.facilities.values() if f.district_code == district and f.type != "health_post"]


def monthly_district_vials(state, district: str, year: int, month: int, quantile: str = "p50") -> float:
    """Forecast vial need for a district-month; falls back to the historical same-month mean."""
    mult = state.demand["pEnvenomed"] * state.demand["vialsPerCase"]
    fc = state.forecast.run.forecast if state.forecast.run is not None else None
    if fc is not None:
        row = fc[(fc["district"] == district) & (fc["date"].dt.year == year) & (fc["date"].dt.month == month)]
        if len(row):
            return float(row.iloc[0][f"bites_{quantile}"]) * mult
    panel = state.panel
    if panel is None:
        return 0.0
    hist = panel[(panel["district"] == district) & (panel["date"].dt.month == month)]["bites"]
    base = float(hist.mean()) if len(hist) else 0.0
    return base * mult * (1.5 if quantile == "p90" else 1.0)


def demand_fn(state, quantile: str = "p50"):
    cache: dict = {}

    def fn(facility_id: str, product_code: str, start: date, end: date) -> float:
        f = state.facilities.get(facility_id)
        if f is None or end <= start:
            return 0.0
        n = max(1, len(_stocking(state, f.district_code)))
        total, d = 0.0, start
        while d < end:
            dim = calendar.monthrange(d.year, d.month)[1]
            month_end = date(d.year, d.month, dim) + timedelta(days=1)
            days = (min(end, month_end) - d).days
            key = (f.district_code, d.year, d.month)
            if key not in cache:
                cache[key] = monthly_district_vials(state, f.district_code, d.year, d.month, quantile)
            total += cache[key] / n / dim * days
            d = month_end
        return total

    return fn


# ------------------------------------------------------------------ alerts

def alerts(state, now: datetime) -> list[dict]:
    out = []
    cat = state.catalog
    for f in state.facilities.values():
        if f.type == "health_post":
            continue
        st = state.ledger.state(f.id, now)
        usable = st.usable(cat, None, now.date())
        status = stock_status(f, usable)
        brief = facility_brief(f)
        if status == "stockout":
            out.append({"type": "STOCKOUT", "severity": "urgent", "facility": brief,
                        "text": f"{f.name} has no usable antivenom."})
        elif status == "low":
            out.append({"type": "STOCK_BELOW_RESERVE", "severity": "high", "facility": brief,
                        "text": f"{usable} vials, below the {f.min_reserve_vials}-vial reserve."})
        h = hours_since(st.last_verified_at, now)
        if h > STALE_HOURS:
            txt = "Never reported." if h == float("inf") else f"No stock report for {round(h / 24)} days."
            out.append({"type": "STALE_REPORT", "severity": "medium", "facility": brief, "text": txt})
        q = st.quarantined(cat)
        if q:
            out.append({"type": "COLD_CHAIN_BREACH", "severity": "urgent", "facility": brief,
                        "text": f"{q} vials quarantined pending cold-chain review."})
    for r in expiry.scan(state.ledger, state.facilities.values(), now, demand_fn(state)):
        if r.status in ("threshold", "at_risk"):
            out.append({"type": f"EXPIRY_{r.threshold or 120}", "severity": "high" if (r.days_left or 0) <= 30 else "medium",
                        "facility": facility_brief(state.facilities[r.facility_id]),
                        "text": f"Lot {state.catalog.batches[r.batch_id].lot_number}: {r.usable} vials expire in "
                                f"{r.days_left} days ({r.surplus_at_risk} likely unused)."})
    nxt = (now.replace(day=1) + timedelta(days=32)).replace(day=1)
    for district in sorted({f.district_code for f in state.facilities.values()}):
        need = monthly_district_vials(state, district, nxt.year, nxt.month)
        stock = sum(state.ledger.state(f.id, now).usable(cat) for f in _stocking(state, district))
        if need > 5 and need > 1.5 * stock:
            out.append({"type": "FORECAST_SURGE", "severity": "medium", "facility": None, "district": district,
                        "text": f"{district}: next month P50 need ≈ {round(need)} vials vs {stock} in stock."})
    return sorted(out, key=lambda a: SEVERITY_RANK[a["severity"]])


def notify_stock_change(state, facility_id: str, now: datetime) -> None:
    f = state.facilities[facility_id]
    usable = state.ledger.state(f.id, now).usable(state.catalog)
    status = stock_status(f, usable)
    if status in ("stockout", "low"):
        officers = [f"officer:{u.email}" for u in state.users.values()
                    if u.role == "provincial_officer" and (u.province in (None, f.province))]
        state.notifier.notify(f"{status}:{f.id}", officers,
                              f"Bish {status.upper()}: {f.name} has {usable} usable vials.", now)


# ------------------------------------------------------------------ expiry & redistribution

def expiry_risks(state, now: datetime) -> list[dict]:
    rs = expiry.scan(state.ledger, state.facilities.values(), now, demand_fn(state))
    rs = [r for r in rs if r.status != "unknown_expiry"]
    return [risk_json(state, r) for r in sorted(rs, key=lambda r: r.days_left if r.days_left is not None else 9999)]


def _active_keys(state) -> set:
    return {(t.proposal.donor_id, t.proposal.receiver_id, t.proposal.batch_id)
            for t in state.transfers.transfers.values() if t.status.value in ("proposed", "approved", "dispatched")}


def propose_all(state, proposals, now: datetime, actor: str) -> int:
    active = _active_keys(state)
    n = 0
    for p in proposals:
        key = (p.donor_id, p.receiver_id, p.batch_id)
        if key in active:
            continue
        active.add(key)
        state.transfers.propose(p, now, actor)
        n += 1
    return n


def generate_plan(state, now: datetime, actor: str = "engine") -> int:
    proposals = []
    cat = state.catalog
    for f in state.facilities.values():
        if f.type == "health_post":
            continue
        usable = state.ledger.state(f.id, now).usable(cat)
        if stock_status(f, usable) in ("stockout", "low"):
            want = max(2 * f.min_reserve_vials - usable, 10)
            proposals += redistribution.emergency(state.ledger, state.facilities.values(), f.id, want,
                                                  f.default_product, now).proposals
    risks = expiry.scan(state.ledger, state.facilities.values(), now, demand_fn(state))
    proposals += redistribution.expiry_prevention(state.ledger, state.facilities.values(), risks, now,
                                                  demand_fn(state, "p90")).proposals
    n = propose_all(state, proposals, now, actor)
    persistence.save(state)
    return n


def pre_season(state, now: datetime, province: str | None, months: int = 4, product: str = "PSV") -> dict:
    """Min-cost-flow plan (not persisted) to position stock for the next ``months`` months at P90."""
    facs = [f for f in state.facilities.values()
            if f.type != "health_post" and (province is None or f.province == province)]
    fn = demand_fn(state, "p90")
    start = now.date()
    end = start + timedelta(days=30 * months)
    needs = [SeasonNeed(f.id, state.ledger.state(f.id, now).usable(state.catalog, product), fn(f.id, product, start, end))
             for f in facs]
    plan = redistribution.pre_season_plan(facs, needs, state.catalog.products[product])
    return {
        "proposals": [{"donorId": p.donor_id, "receiverId": p.receiver_id, "product": p.product_code,
                       "qty": p.qty, "eta": p.eta_min, "reason": p.reason} for p in plan.proposals],
        "shortfall": plan.shortfall, "notes": plan.notes,
        "needs": [{"facilityId": n.facility_id, "usable": n.usable, "needP90": round(n.need_p90, 1)} for n in needs],
    }


# ------------------------------------------------------------------ SMS

def handle_sms(state, phone: str, text: str, now: datetime, message_id: str | None = None) -> dict:
    reply = state.sms.handle(phone, text, now, message_id)
    sender = state.senders.get(phone)
    fid = sender.facility_id if sender else None
    text_out = reply.text

    if reply.action == "emergency_request":
        plan = redistribution.emergency(state.ledger, state.facilities.values(), reply.payload["facility"],
                                        reply.payload["qty"], reply.payload["product"], now)
        n = propose_all(state, plan.proposals, now, f"sms:{phone}")
        text_out = (f"Bish: request for {reply.payload['qty']} received. {n} donor transfer(s) proposed"
                    + (f", {plan.shortfall[fid]} short." if plan.shortfall.get(fid) else "."))
    elif reply.action == "confirm_transfer":
        match = [t for t in state.transfers.transfers.values()
                 if t.status.value == "approved" and t.proposal.confirm_code == reply.payload["code"]
                 and t.proposal.donor_id == fid]
        if match:
            state.transfers.dispatch(match[0].id, now, f"sms:{phone}")
            text_out = f"Bish: transfer #{match[0].id} dispatched. Receiver will confirm."
        else:
            text_out = "Bish: no approved transfer with that code."
    elif reply.action == "review":
        state.review_queue.appendleft({"at": now, "phone": phone, "text": text})

    if fid:
        notify_stock_change(state, fid, now)
    state.sms_log.appendleft({"at": now, "facilityId": fid, "phone": phone, "channel": "sms",
                              "raw": text, "reply": text_out, "action": reply.action})
    persistence.save(state)
    return {"reply": text_out, "action": reply.action}


# ------------------------------------------------------------------ data quality

def data_quality(state, now: datetime) -> dict:
    rows = []
    start = now - timedelta(days=28)
    for f in state.facilities.values():
        if f.type == "health_post":
            continue
        fb = state.feedback.get(f.id, {"shown": 0, "didnt_have_it": 0})
        r = trust.reliability(state.ledger, f.id, start, now, searches_shown=fb["shown"],
                              didnt_have_it=fb["didnt_have_it"])
        h = hours_since(state.ledger.state(f.id, now).last_verified_at, now)
        from bish_core.domain import freshness_of
        rows.append({
            "facility": facility_brief(f), "hours": None if h == float("inf") else round(h, 1),
            "freshness": freshness_of(state.ledger.state(f.id, now).last_verified_at, now).value,
            "reportingRate": r.reporting_rate, "discrepancyRate": r.discrepancy_rate,
            "negFeedback": r.negative_feedback_rate, "reliability": r.score,
        })
    rows.sort(key=lambda r: r["reliability"])
    fresh = [r for r in rows if r["hours"] is not None and r["hours"] <= STALE_HOURS]
    searches = sum(v["shown"] for v in state.feedback.values())
    didnt = sum(v["didnt_have_it"] for v in state.feedback.values())
    return {"rows": rows, "verifiedShare": len(fresh) / len(rows) if rows else 0.0,
            "feedback": {"searches": searches, "didntHaveIt": didnt}}


def record_locator_shown(state, result) -> None:
    for m in result.verified + result.unconfirmed:
        fb = state.feedback.setdefault(m.facility.id, {"shown": 0, "didnt_have_it": 0})
        fb["shown"] += 1


def run_locator(state, lat: float, lon: float, now: datetime, neurotoxic: bool):
    res = locate(state.ledger, state.facilities.values(), lat, lon, now, state.locator_config(),
                 neurotoxic_hint=neurotoxic)
    record_locator_shown(state, res)
    return res


def coverage_ratio(usable: int, need: float) -> float | None:
    return None if need <= 0 else round(usable / need, 3)


def ceil(x: float) -> int:
    return int(math.ceil(x))
