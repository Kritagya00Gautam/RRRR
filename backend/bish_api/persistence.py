"""JSON snapshot persistence (pilot-scale). Written atomically after each write.

Production target is Postgres + PostGIS (description.md §8); the snapshot
format mirrors those tables: facility, product, batch, stock_event, transfer.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

from bish_core.domain import Batch, Catalog, DataSource, Facility, Formulation, Product
from bish_core.ledger import EventType, Ledger, StockEvent
from bish_core.redistribution import TransferProposal
from bish_core.sms_handler import Sender
from bish_core.transfers import Status, Transfer, TransferService

from .config import Settings
from .security import User

log = logging.getLogger("bish")
FILE = "bish_state.json"


def _dt(v):
    return v.isoformat() if isinstance(v, (datetime, date)) else v


def _parse_dt(s):
    return datetime.fromisoformat(s) if s else None


def _parse_date(s):
    return date.fromisoformat(s) if s else None


def dump(state) -> dict:
    cat = state.catalog
    return {
        "version": 1,
        "data_source": state.data_source.value,
        "products": [{**asdict(p), "formulation": p.formulation.value, "target_species": sorted(p.target_species)}
                     for p in cat.products.values()],
        "batches": [{**asdict(b), "expiry_date": _dt(b.expiry_date)} for b in cat.batches.values()],
        "facilities": [{**asdict(f), "opening_hours": list(f.opening_hours) if f.opening_hours else None}
                       for f in state.facilities.values()],
        "events": [{**asdict(e), "type": e.type.value, "data_source": e.data_source.value,
                    "occurred_at": _dt(e.occurred_at)} for e in state.ledger.events()],
        "transfers": [{
            "id": t.id, "status": t.status.value, "approved_at": _dt(t.approved_at),
            "history": [[_dt(a), s.value, actor] for a, s, actor in t.history],
            "proposal": {**asdict(t.proposal), "batch_expiry": _dt(t.proposal.batch_expiry)},
        } for t in state.transfers.transfers.values()],
        "users": [asdict(u) for u in state.users.values()],
        "senders": {ph: asdict(s) for ph, s in state.senders.items()},
        "cases": state.cases,
        "feedback": state.feedback,
        "demand": state.demand,
    }


def save(state) -> None:
    d = state.settings.data_dir
    if not d:
        return
    Path(d).mkdir(parents=True, exist_ok=True)
    data = json.dumps(dump(state), default=_dt)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(data)
    os.replace(tmp, Path(d) / FILE)


def load(settings: Settings):
    from .state import AppState

    path = Path(settings.data_dir) / FILE
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    cat = Catalog()
    for p in raw["products"]:
        cat.add_product(Product(p["code"], p["name"], Formulation(p["formulation"]),
                                frozenset(p["target_species"]), p.get("valency", "polyvalent"),
                                p.get("manufacturer", "")))
    for b in raw["batches"]:
        cat.add_batch(Batch(b["id"], b["product_code"], b["lot_number"], _parse_date(b["expiry_date"])))
    facilities = {}
    for f in raw["facilities"]:
        f["opening_hours"] = tuple(f["opening_hours"]) if f.get("opening_hours") else None
        facilities[f["id"]] = Facility(**f)
    ledger = Ledger(cat)
    for e in sorted(raw["events"], key=lambda e: e["seq"]):
        e = dict(e)
        e.pop("seq")
        e["type"] = EventType(e["type"])
        e["data_source"] = DataSource(e["data_source"])
        e["occurred_at"] = _parse_dt(e["occurred_at"])
        ledger.record(StockEvent(**e))
    ds = DataSource(raw.get("data_source", "real"))
    svc = TransferService(ledger, facilities, data_source=ds)
    for t in raw["transfers"]:
        p = dict(t["proposal"])
        p["batch_expiry"] = _parse_date(p["batch_expiry"])
        tr = Transfer(t["id"], TransferProposal(**p), Status(t["status"]),
                      [(_parse_dt(a), Status(s), actor) for a, s, actor in t["history"]],
                      _parse_dt(t["approved_at"]))
        svc.transfers[tr.id] = tr
    state = AppState(settings, cat, facilities, ledger, svc,
                     users={u["email"]: User(**u) for u in raw["users"]},
                     senders={ph: Sender(**s) for ph, s in raw["senders"].items()},
                     data_source=ds)
    state.cases = raw.get("cases", [])
    state.feedback = raw.get("feedback", {})
    state.demand = raw.get("demand") or {"pEnvenomed": settings.p_envenomed, "vialsPerCase": settings.vials_per_case}
    if settings.demo:
        from bish_core.simulator import simulate_panel
        import pandas as pd
        from .state import utcnow
        now = utcnow()
        panel = simulate_panel(n_districts=settings.sim_districts, start_year=settings.sim_start_year, end_year=now.year)
        state.panel = panel[panel["date"] < pd.Timestamp(now.year, now.month, 1)].reset_index(drop=True)
    else:
        state.forecast.status = "unavailable"
        state.forecast.error = "No district panel loaded."
    return state
