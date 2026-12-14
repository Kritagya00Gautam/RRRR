"""bish_core objects -> JSON shapes consumed by the frontend (src/api/client.js)."""

from __future__ import annotations

import calendar
from datetime import date, datetime, time

from bish_core.domain import DataSource, freshness_of, hours_since
from bish_core.expiry import ExpiryRisk
from bish_core.locator import LocatorResult, Match
from bish_core.transfers import Transfer


def ms(v) -> int | None:
    """Epoch milliseconds (UTC) for a naive-UTC datetime or a date (end of day)."""
    if v is None:
        return None
    if isinstance(v, date) and not isinstance(v, datetime):
        v = datetime.combine(v, time(0, 0))
    return calendar.timegm(v.timetuple()) * 1000 + v.microsecond // 1000


def finite(x):
    return None if x is None or x == float("inf") else round(x, 2)


def facility_brief(f) -> dict:
    return {"id": f.id, "name": f.name, "district": f.district_code, "province": f.province}


def stock_status(f, usable: int) -> str:
    if f.type == "health_post" and usable == 0:
        return "none"
    if usable == 0:
        return "stockout"
    if usable < f.min_reserve_vials:
        return "low"
    return "ok"


def facility_json(state, f, now: datetime, include_batches: bool = True) -> dict:
    cat = state.catalog
    st = state.ledger.state(f.id, now)
    usable = st.usable(cat, None, now.date())
    sources = {e.data_source for e in state.ledger.events(f.id)}
    out = {
        **facility_brief(f),
        "lat": f.lat, "lon": f.lon, "type": f.type,
        "coldChain": f.cold_chain_2_8c, "ventilator": f.has_ventilator, "dialysis": f.has_dialysis,
        "minReserve": f.min_reserve_vials, "phone": f.phone or "",
        "lastVerifiedAt": ms(st.last_verified_at),
        "dataSource": (DataSource.SIMULATED if DataSource.SIMULATED in sources else DataSource.REAL).value,
        "usable": usable,
        "reserved": st.reserved(cat),
        "quarantined": st.quarantined(cat),
        "expired": st.expired(cat, None, now.date()),
        "status": stock_status(f, usable),
        "freshness": freshness_of(st.last_verified_at, now).value,
        "discrepancies": len(st.discrepancies),
    }
    if include_batches:
        out["batches"] = [
            {"id": bid, "product": cat.batches[bid].product_code, "lot": cat.batches[bid].lot_number,
             "expiresAt": ms(cat.batches[bid].expiry_date),
             "usable": bal.usable, "reserved": bal.reserved, "quarantined": bal.quarantined}
            for bid, bal in st.balances.items() if bal.usable or bal.reserved or bal.quarantined
        ]
    return out


def transfer_json(t: Transfer) -> dict:
    p = t.proposal
    return {
        "id": t.id, "donorId": p.donor_id, "receiverId": p.receiver_id, "product": p.product_code,
        "batchId": p.batch_id, "expiresAt": ms(p.batch_expiry), "qty": p.qty, "eta": p.eta_min,
        "reason": p.reason, "status": t.status.value, "code": p.confirm_code,
        "history": [{"at": ms(a), "status": s.value, "actor": actor} for a, s, actor in t.history],
    }


def risk_json(state, r: ExpiryRisk) -> dict:
    status = {"expired": "expired", "unknown_expiry": "unknown", "at_risk": "120"}.get(r.status, str(r.threshold))
    b = state.catalog.batches[r.batch_id]
    return {
        "facility": facility_brief(state.facilities[r.facility_id]),
        "batch": {"id": b.id, "product": b.product_code, "lot": b.lot_number,
                  "expiresAt": ms(b.expiry_date), "usable": r.usable},
        "daysLeft": r.days_left, "expectedUse": r.expected_use, "surplus": r.surplus_at_risk,
        "transferable": r.transferable, "status": status,
    }


def match_json(state, m: Match, now: datetime) -> dict:
    return {
        "facility": facility_json(state, m.facility, now, include_batches=False),
        "eta": m.eta_min, "vials": m.usable_vials, "freshness": m.freshness.value,
        "hours": finite(m.hours_since_verified), "score": m.score, "dataSource": m.data_source.value,
    }


def locate_json(state, res: LocatorResult, now: datetime) -> dict:
    return {
        "verified": [match_json(state, m, now) for m in res.verified],
        "unconfirmed": [match_json(state, m, now) for m in res.unconfirmed],
        "nearestAny": match_json(state, res.nearest_any, now) if res.nearest_any else None,
        "routingEstimated": any("straight-line" in w for w in res.warnings),
        "warnings": res.warnings,
    }


def hours(state, f, now) -> float | None:
    return finite(hours_since(state.ledger.state(f.id, now).last_verified_at, now))
