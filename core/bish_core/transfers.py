"""Transfer lifecycle and its effect on the ledger (description.md §12.4).

    proposed -> approved -> dispatched -> received
        \\-> cancelled      \\-> failed -> proposed (re-plan)

* Approving reserves the vials at the donor (soft hold).
* A reservation not dispatched within ``RESERVATION_TTL`` is released.
* Dispatch: release the hold + TRANSFER_OUT at the donor.
* Receive: TRANSFER_IN at the receiver (same batch, so expiry follows the vials).
* Liquid product cannot be received by a facility without a 2–8 °C cold chain.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

from .domain import DataSource, Facility
from .ledger import EventType, Ledger, StockEvent
from .redistribution import TransferProposal

RESERVATION_TTL = timedelta(minutes=60)


class Status(str, Enum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    DISPATCHED = "dispatched"
    RECEIVED = "received"
    CANCELLED = "cancelled"
    FAILED = "failed"


ALLOWED = {
    Status.PROPOSED: {Status.APPROVED, Status.CANCELLED},
    Status.APPROVED: {Status.DISPATCHED, Status.CANCELLED},
    Status.DISPATCHED: {Status.RECEIVED, Status.FAILED},
    Status.FAILED: {Status.PROPOSED},
    Status.RECEIVED: set(),
    Status.CANCELLED: set(),
}


class TransitionError(ValueError):
    pass


@dataclass
class Transfer:
    id: int
    proposal: TransferProposal
    status: Status = Status.PROPOSED
    history: list[tuple[datetime, Status, str]] = field(default_factory=list)
    approved_at: datetime | None = None

    def _move(self, new: Status, at: datetime, actor: str) -> None:
        if new not in ALLOWED[self.status]:
            raise TransitionError(f"transfer {self.id}: {self.status.value} -> {new.value} not allowed")
        self.status = new
        self.history.append((at, new, actor))


class TransferService:
    def __init__(self, ledger: Ledger, facilities: dict[str, Facility],
                 data_source: DataSource = DataSource.REAL):
        self.ledger = ledger
        self.facilities = facilities
        self.data_source = data_source
        self.transfers: dict[int, Transfer] = {}

    def _event(self, fid: str, etype: EventType, t: Transfer, at: datetime, actor: str) -> None:
        p = t.proposal
        self.ledger.record(StockEvent(
            fid, etype, p.qty, at, product_code=p.product_code, batch_id=p.batch_id,
            channel="api", reported_by=actor, data_source=self.data_source,
            raw_message=f"transfer {t.id}",
            idempotency_key=f"transfer:{t.id}:{len(t.history)}:{etype.value}"))

    def propose(self, p: TransferProposal, at: datetime, actor: str = "engine") -> Transfer:
        t = Transfer(len(self.transfers), p)
        t.history.append((at, Status.PROPOSED, actor))
        self.transfers[t.id] = t
        return t

    def approve(self, tid: int, at: datetime, actor: str) -> Transfer:
        t = self.transfers[tid]
        p = t.proposal
        donor = self.facilities[p.donor_id]
        st = self.ledger.state(donor.id, at)
        avail = st.usable(self.ledger.catalog, p.product_code, at.date()) - donor.min_reserve_vials
        if avail < p.qty:
            raise TransitionError(f"donor {donor.id} would drop below its reserve ({avail} available)")
        t._move(Status.APPROVED, at, actor)
        t.approved_at = at
        self._event(p.donor_id, EventType.RESERVE, t, at, actor)
        return t

    def dispatch(self, tid: int, at: datetime, actor: str) -> Transfer:
        t = self.transfers[tid]
        t._move(Status.DISPATCHED, at, actor)
        self._event(t.proposal.donor_id, EventType.RELEASE, t, at, actor)
        self._event(t.proposal.donor_id, EventType.TRANSFER_OUT, t, at, actor)
        return t

    def receive(self, tid: int, at: datetime, actor: str) -> Transfer:
        t = self.transfers[tid]
        recv = self.facilities[t.proposal.receiver_id]
        product = self.ledger.catalog.products[t.proposal.product_code]
        if not recv.can_store(product):
            t._move(Status.FAILED, at, actor)
            raise TransitionError(f"{recv.id} cannot keep {product.formulation.value} antivenom cold")
        t._move(Status.RECEIVED, at, actor)
        self._event(recv.id, EventType.TRANSFER_IN, t, at, actor)
        return t

    def cancel(self, tid: int, at: datetime, actor: str) -> Transfer:
        t = self.transfers[tid]
        was_approved = t.status is Status.APPROVED
        t._move(Status.CANCELLED, at, actor)
        if was_approved:
            self._event(t.proposal.donor_id, EventType.RELEASE, t, at, actor)
        return t

    def fail(self, tid: int, at: datetime, actor: str, reason: str = "") -> Transfer:
        t = self.transfers[tid]
        t._move(Status.FAILED, at, actor or reason)
        return t

    def expire_reservations(self, now: datetime, ttl: timedelta = RESERVATION_TTL) -> list[Transfer]:
        out = []
        for t in self.transfers.values():
            if t.status is Status.APPROVED and t.approved_at and now - t.approved_at > ttl:
                self.cancel(t.id, now, "reservation-timeout")
                out.append(t)
        return out
