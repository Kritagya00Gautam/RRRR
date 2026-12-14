"""Append-only stock ledger (description.md §8, §10.1).

The ledger is the single source of truth. Stock is never updated in place:
every change is an event and current stock is *derived* by replaying events in
``(occurred_at, seq)`` order, so SMS that arrive out of order are handled.

Fixes relative to the draft design
----------------------------------
* ``count`` events are absolute. Current stock is "last count + deltas since",
  not ``SUM(qty_delta)``. Each count is reconciled against the expected
  balance and the difference is logged as a discrepancy (feeds §16 trust).
* ``last_verified_at`` only moves on events that physically confirm stock
  (count, receive, transfer-in). A ``USED`` report does not make a facility's
  stock look freshly verified.
* Product-level counts without a lot (``AV 12``) stay batch-aware: surplus
  vials go into an explicit ``UNBATCHED`` pseudo-batch with unknown expiry,
  and shortfalls are deducted FEFO.
* Expired vials are derived at query time from batch expiry and are never
  counted as usable (they are reported separately for a regulator decision).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from enum import Enum

from .domain import Batch, Catalog, DataSource, Formulation


class EventType(str, Enum):
    COUNT = "count"                # absolute physical count of usable vials
    RECEIVE = "receive"            # new stock from a supplier/store
    USE = "use"                    # administered to patients
    TRANSFER_OUT = "transfer_out"
    TRANSFER_IN = "transfer_in"
    RESERVE = "reserve"            # soft hold for an emergency transfer
    RELEASE = "release"            # undo a reservation
    QUARANTINE = "quarantine"      # e.g. cold-chain breach
    UNQUARANTINE = "unquarantine"  # cleared after review
    WASTE = "waste"                # broken, contaminated, destroyed
    UNDO = "undo"                  # voids the event referenced by ref_seq


VERIFYING_EVENTS = {EventType.COUNT, EventType.RECEIVE, EventType.TRANSFER_IN}
DEDUCTING_EVENTS = {EventType.USE, EventType.TRANSFER_OUT, EventType.WASTE}
UNDO_WINDOW = timedelta(minutes=30)


@dataclass(frozen=True)
class StockEvent:
    facility_id: str
    type: EventType
    qty: int
    occurred_at: datetime
    product_code: str | None = None
    batch_id: str | None = None
    channel: str = "api"
    reported_by: str | None = None
    idempotency_key: str | None = None
    data_source: DataSource = DataSource.REAL
    raw_message: str | None = None
    ref_seq: int | None = None   # UNDO target, or transfer id for reservations
    seq: int = -1                # assigned by the ledger

    def __post_init__(self) -> None:
        if self.qty < 0:
            raise ValueError("qty must be >= 0; the event type carries the sign")
        if self.type is not EventType.UNDO and not (self.product_code or self.batch_id):
            raise ValueError("stock events need a product_code or batch_id")


@dataclass
class BatchBalance:
    usable: int = 0
    reserved: int = 0
    quarantined: int = 0


@dataclass(frozen=True)
class Discrepancy:
    seq: int
    occurred_at: datetime
    product_code: str
    expected: int
    reported: int
    kind: str  # "count_mismatch" | "insufficient_stock"

    @property
    def diff(self) -> int:
        return self.reported - self.expected


@dataclass
class FacilityStock:
    facility_id: str
    as_of: datetime
    balances: dict[str, BatchBalance] = field(default_factory=dict)
    last_verified_at: datetime | None = None
    last_event_at: datetime | None = None
    discrepancies: list[Discrepancy] = field(default_factory=list)

    def _rows(self, catalog: Catalog, product_code: str | None):
        for bid, bal in self.balances.items():
            b = catalog.batches[bid]
            if product_code is None or b.product_code == product_code:
                yield b, bal

    def usable(self, catalog: Catalog, product_code: str | None = None, today: date | None = None) -> int:
        today = today or self.as_of.date()
        return sum(bal.usable for b, bal in self._rows(catalog, product_code) if not b.is_expired(today))

    def expired(self, catalog: Catalog, product_code: str | None = None, today: date | None = None) -> int:
        today = today or self.as_of.date()
        return sum(
            bal.usable + bal.reserved for b, bal in self._rows(catalog, product_code) if b.is_expired(today)
        )

    def reserved(self, catalog: Catalog, product_code: str | None = None) -> int:
        return sum(bal.reserved for _, bal in self._rows(catalog, product_code))

    def quarantined(self, catalog: Catalog, product_code: str | None = None) -> int:
        return sum(bal.quarantined for _, bal in self._rows(catalog, product_code))

    def usable_batches(self, catalog: Catalog, product_code: str | None = None, today: date | None = None):
        """(batch, usable_qty) in FEFO order; unknown expiry last."""
        today = today or self.as_of.date()
        rows = [
            (b, bal.usable)
            for b, bal in self._rows(catalog, product_code)
            if bal.usable > 0 and not b.is_expired(today)
        ]
        return sorted(rows, key=lambda r: (r[0].expiry_date is None, r[0].expiry_date or date.max, r[0].id))


class Ledger:
    def __init__(self, catalog: Catalog):
        self.catalog = catalog
        self._events: list[StockEvent] = []
        self._by_key: dict[str, StockEvent] = {}

    # ------------------------------------------------------------- writing
    def record(self, event: StockEvent) -> tuple[StockEvent, bool]:
        """Append an event. Returns (event, created). Gateway retries are idempotent."""
        if event.idempotency_key and event.idempotency_key in self._by_key:
            return self._by_key[event.idempotency_key], False
        if event.batch_id is not None and event.batch_id not in self.catalog.batches:
            raise KeyError(f"unknown batch {event.batch_id!r}")
        if event.product_code is not None and event.product_code not in self.catalog.products:
            raise KeyError(f"unknown product {event.product_code!r}")
        if event.type is EventType.UNDO:
            target = self.get(event.ref_seq)
            if target is None or target.type is EventType.UNDO:
                raise ValueError("UNDO must reference an existing non-undo event")
        ev = replace(event, seq=len(self._events))
        self._events.append(ev)
        if ev.idempotency_key:
            self._by_key[ev.idempotency_key] = ev
        return ev, True

    def undo_last(self, facility_id: str, reported_by: str, now: datetime,
                  window: timedelta = UNDO_WINDOW) -> StockEvent | None:
        """Reverse the reporter's most recent event at this facility, within the window."""
        voided = self._voided()
        for ev in reversed(self._events):
            if (ev.facility_id == facility_id and ev.reported_by == reported_by
                    and ev.type is not EventType.UNDO and ev.seq not in voided):
                if now - ev.occurred_at > window:
                    return None
                undo, _ = self.record(StockEvent(
                    facility_id, EventType.UNDO, 0, now, ref_seq=ev.seq,
                    reported_by=reported_by, channel=ev.channel, data_source=ev.data_source,
                ))
                return undo
        return None

    # ------------------------------------------------------------- reading
    def has_key(self, idempotency_key: str) -> bool:
        return idempotency_key in self._by_key

    def get(self, seq: int | None) -> StockEvent | None:
        if seq is None or not 0 <= seq < len(self._events):
            return None
        return self._events[seq]

    def events(self, facility_id: str | None = None) -> list[StockEvent]:
        return [e for e in self._events if facility_id is None or e.facility_id == facility_id]

    def facility_ids(self) -> set[str]:
        return {e.facility_id for e in self._events}

    def _voided(self) -> set[int]:
        return {e.ref_seq for e in self._events if e.type is EventType.UNDO}

    def historical_max(self, facility_id: str, product_code: str | None = None) -> int | None:
        vals = [
            e.qty for e in self._events
            if e.facility_id == facility_id and e.type in (EventType.COUNT, EventType.RECEIVE)
            and (product_code is None or self._product_of(e) == product_code)
        ]
        return max(vals) if vals else None

    def _product_of(self, e: StockEvent) -> str:
        if e.batch_id:
            return self.catalog.batches[e.batch_id].product_code
        return e.product_code  # type: ignore[return-value]

    def state(self, facility_id: str, as_of: datetime) -> FacilityStock:
        voided = self._voided()
        evs = sorted(
            (e for e in self._events
             if e.facility_id == facility_id and e.occurred_at <= as_of
             and e.type is not EventType.UNDO and e.seq not in voided),
            key=lambda e: (e.occurred_at, e.seq),
        )
        st = FacilityStock(facility_id, as_of)
        for e in evs:
            self._apply(st, e)
            st.last_event_at = e.occurred_at
            if e.type in VERIFYING_EVENTS:
                st.last_verified_at = e.occurred_at
        return st

    # ------------------------------------------------------------- replay
    def _bal(self, st: FacilityStock, batch_id: str) -> BatchBalance:
        return st.balances.setdefault(batch_id, BatchBalance())

    def _fefo(self, st: FacilityStock, product: str, day: date, pool: str = "usable") -> list[tuple[Batch, BatchBalance]]:
        rows = [
            (self.catalog.batches[bid], bal) for bid, bal in st.balances.items()
            if self.catalog.batches[bid].product_code == product and getattr(bal, pool) > 0
        ]
        # non-expired first (FEFO), unknown expiry after dated stock, expired last
        def key(r):
            b = r[0]
            expired = b.is_expired(day)
            return (expired, b.expiry_date is None, b.expiry_date or date.max, b.id)
        return sorted(rows, key=key)

    def _take(self, st: FacilityStock, e: StockEvent, qty: int, src: str, dst: str | None) -> int:
        """Move qty from pool `src` to pool `dst` (None = leaves the facility). Returns qty moved."""
        day = e.occurred_at.date()
        if e.batch_id:
            rows = [(self.catalog.batches[e.batch_id], self._bal(st, e.batch_id))]
        else:
            rows = self._fefo(st, e.product_code, day, src)  # type: ignore[arg-type]
        left = qty
        for _, bal in rows:
            if left == 0:
                break
            n = min(left, getattr(bal, src))
            setattr(bal, src, getattr(bal, src) - n)
            if dst:
                setattr(bal, dst, getattr(bal, dst) + n)
            left -= n
        return qty - left

    def _apply(self, st: FacilityStock, e: StockEvent) -> None:
        t = e.type
        product = self._product_of(e)
        day = e.occurred_at.date()

        if t in (EventType.RECEIVE, EventType.TRANSFER_IN):
            bid = e.batch_id or self.catalog.unbatched(product).id
            self._bal(st, bid).usable += e.qty

        elif t in DEDUCTING_EVENTS:
            moved = self._take(st, e, e.qty, "usable", None)
            if moved < e.qty:
                st.discrepancies.append(Discrepancy(
                    e.seq, e.occurred_at, product, expected=moved, reported=e.qty, kind="insufficient_stock"))

        elif t is EventType.COUNT:
            # the very first record for a product is an opening balance, not a mismatch
            opening = not any(self.catalog.batches[b].product_code == product for b in st.balances)
            if e.batch_id:
                bal = self._bal(st, e.batch_id)
                expected = bal.usable
                bal.usable = e.qty
            else:
                expected = st.usable(self.catalog, product, day)
                diff = e.qty - expected
                if diff < 0:
                    self._take(st, replace(e, batch_id=None, product_code=product), -diff, "usable", None)
                elif diff > 0:
                    self._bal(st, self.catalog.unbatched(product).id).usable += diff
            if e.qty != expected and not opening:
                st.discrepancies.append(Discrepancy(
                    e.seq, e.occurred_at, product, expected=expected, reported=e.qty, kind="count_mismatch"))

        elif t is EventType.RESERVE:
            self._take(st, e, e.qty, "usable", "reserved")
        elif t is EventType.RELEASE:
            self._take(st, e, e.qty, "reserved", "usable")
        elif t is EventType.QUARANTINE:
            self._take(st, e, e.qty, "usable", "quarantined")
        elif t is EventType.UNQUARANTINE:
            self._take(st, e, e.qty, "quarantined", "usable")

    # ------------------------------------------------------------- helpers
    def quarantine_formulation(self, facility_id: str, formulation: Formulation, now: datetime,
                               reason: str, data_source: DataSource = DataSource.REAL,
                               channel: str = "sensor") -> list[StockEvent]:
        """Quarantine every usable vial of the given formulation (cold-chain breach)."""
        st = self.state(facility_id, now)
        out = []
        for bid, bal in st.balances.items():
            b = self.catalog.batches[bid]
            if bal.usable > 0 and self.catalog.products[b.product_code].formulation is formulation:
                ev, _ = self.record(StockEvent(
                    facility_id, EventType.QUARANTINE, bal.usable, now, batch_id=bid,
                    channel=channel, raw_message=reason, data_source=data_source))
                out.append(ev)
        return out
