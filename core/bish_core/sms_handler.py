"""Turns a parsed SMS into ledger events and a reply (description.md §9, Journey B).

This is transport-agnostic: the backend's webhook passes ``(phone, text,
message_id, now)`` and sends back ``Reply.text``. Rules:

* Unknown senders can only use public commands (SNAKE, HELP); anything else
  changes no stock and is queued for admin review.
* The gateway message id is the idempotency key (gateways retry).
* Implausible quantities need a ``YES`` within 30 minutes before they count.
* Every accepted message is echoed back with the recorded value and UNDO hint.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable

from . import coldchain
from .domain import DataSource, Facility
from .ledger import EventType, Ledger, StockEvent
from .locator import LocatorConfig, format_sms, locate
from .sms import (HELP_TEXT, Command, Parsed, ParseError, confirmation_prompt, fit_one_segment,
                  needs_confirmation, parse)

CONFIRM_WINDOW = timedelta(minutes=30)


@dataclass(frozen=True)
class Sender:
    facility_id: str
    reporter_id: str


@dataclass
class Reply:
    text: str
    action: str | None = None        # "review" | "emergency_request" | "confirm_transfer" | "locate_failed"
    payload: dict = field(default_factory=dict)


class SmsHandler:
    def __init__(
        self,
        ledger: Ledger,
        facilities: dict[str, Facility],
        senders: dict[str, Sender],
        gazetteer: dict[str, tuple[float, float]] | None = None,
        locator_config: LocatorConfig = LocatorConfig(),
        travel_time_fn: Callable | None = None,
        data_source: DataSource = DataSource.REAL,
    ):
        self.ledger = ledger
        self.facilities = facilities
        self.senders = senders
        self.gazetteer = {k.lower(): v for k, v in (gazetteer or {}).items()}
        self.locator_config = locator_config
        self.travel_time_fn = travel_time_fn
        self.data_source = data_source
        self._pending: dict[str, tuple[Parsed, datetime, str]] = {}

    # ------------------------------------------------------------------ entry
    def handle(self, phone: str, text: str, now: datetime, message_id: str | None = None) -> Reply:
        if message_id and self.ledger.has_key(message_id):
            return Reply("Bish: already recorded.")
        p = parse(text)
        if isinstance(p, ParseError):
            return Reply(fit_one_segment(p.reply), "review", {"raw": text, "phone": phone})

        if p.command is Command.HELP:
            return Reply(HELP_TEXT)
        if p.command is Command.SNAKE:
            return self._snake(p, now)

        sender = self.senders.get(phone)
        if sender is None:
            return Reply("Bish: this number is not registered to a facility. Message sent for review.",
                         "review", {"raw": text, "phone": phone})
        fac = self.facilities[sender.facility_id]

        if p.command is Command.YES:
            pend = self._pending.pop(phone, None)
            if not pend or now - pend[1] > CONFIRM_WINDOW:
                return Reply("Bish: nothing to confirm.")
            return self._apply(pend[0], fac, sender, now, pend[2], text, phone, confirmed=True)
        if p.command is Command.NO:
            self._pending.pop(phone, None)
            return Reply("Bish: cancelled. Send the correct number.")

        return self._apply(p, fac, sender, now, message_id, text, phone)

    # ------------------------------------------------------------------ commands
    def _event(self, fac: Facility, sender: Sender, etype: EventType, qty: int, now: datetime,
               key: str | None, raw: str, product: str | None = None, batch: str | None = None) -> StockEvent:
        ev, _ = self.ledger.record(StockEvent(
            fac.id, etype, qty, now, product_code=product if not batch else None, batch_id=batch,
            channel="sms", reported_by=sender.reporter_id, idempotency_key=key,
            data_source=self.data_source, raw_message=raw))
        return ev

    def _apply(self, p: Parsed, fac: Facility, sender: Sender, now: datetime,
               key: str | None, raw: str, phone: str, confirmed: bool = False) -> Reply:
        cat = self.ledger.catalog
        prod = p.product or fac.default_product
        if prod not in cat.products:
            return Reply(f"Bish: unknown product {prod}.")
        hhmm = now.strftime("%H:%M")
        undo = "Wrong? Reply UNDO"

        if p.command in (Command.AV, Command.RECV) and not confirmed:
            if needs_confirmation(p.qty, self.ledger.historical_max(fac.id, prod)):
                self._pending[phone] = (p, now, key)
                return Reply(confirmation_prompt(p.qty))

        if p.command is Command.AV:
            self._event(fac, sender, EventType.COUNT, p.qty, now, key, raw, product=prod)
            return Reply(f"OK {fac.name}: {p.qty} vials {prod} recorded {hhmm}. {undo}")

        if p.command is Command.RECV:
            b = cat.batch_for(prod, p.lot, p.expiry)
            self._event(fac, sender, EventType.RECEIVE, p.qty, now, key, raw, batch=b.id)
            return Reply(f"OK {fac.name}: received {p.qty} {prod} lot {p.lot} exp "
                         f"{p.expiry:%m/%y}. {undo}")

        if p.command is Command.USED:
            batch = None
            if p.lot:
                batch = f"{prod}:{p.lot}"
                if batch not in cat.batches:
                    return Reply(f"Bish: lot {p.lot} not known at {fac.name}. Send USED {p.qty} without lot.")
            self._event(fac, sender, EventType.USE, p.qty, now, key, raw, product=prod, batch=batch)
            left = self.ledger.state(fac.id, now).usable(cat, prod)
            return Reply(f"OK {fac.name}: {p.qty} used, {left} left. {undo}")

        if p.command is Command.OUT:
            if p.target not in self.facilities:
                return Reply(f"Bish: unknown facility code {p.target}.")
            self._event(fac, sender, EventType.TRANSFER_OUT, p.qty, now, key, raw, product=prod)
            return Reply(f"OK {fac.name}: {p.qty} vials out to {p.target}. Receiver must send RECV. {undo}",
                         "transfer_out", {"from": fac.id, "to": p.target, "qty": p.qty})

        if p.command is Command.TEMP:
            evs = coldchain.handle_temp_report(self.ledger, fac.id, bool(p.temp_ok), now,
                                               self.data_source, channel="sms")
            if p.temp_ok:
                return Reply(f"OK {fac.name}: cold chain OK {hhmm}.")
            n = sum(e.qty for e in evs)
            return Reply(f"Bish: {n} liquid vials at {fac.name} quarantined pending review. Use lyophilised stock.",
                         "cold_chain_breach", {"facility": fac.id, "quarantined": n})

        if p.command is Command.NEED:
            return Reply(f"Bish: request for {p.qty} {prod} received. Finding nearest donor...",
                         "emergency_request", {"facility": fac.id, "qty": p.qty, "product": prod})

        if p.command is Command.STATUS:
            st = self.ledger.state(fac.id, now)
            return Reply(f"Bish {fac.name}: {st.usable(cat, prod)} usable {prod}, "
                         f"{st.quarantined(cat, prod)} quarantined, {st.expired(cat, prod)} expired.")

        if p.command is Command.UNDO:
            ev = self.ledger.undo_last(fac.id, sender.reporter_id, now)
            if ev is None:
                return Reply("Bish: nothing to undo (only within 30 min).")
            target = self.ledger.get(ev.ref_seq)
            return Reply(f"Bish: undone {target.type.value} {target.qty}.")

        if p.command is Command.OK:
            return Reply("Bish: confirmation received.", "confirm_transfer",
                         {"facility": fac.id, "code": p.code})

        return Reply(HELP_TEXT)  # pragma: no cover

    def _snake(self, p: Parsed, now: datetime) -> Reply:
        loc = self.gazetteer.get((p.place or "").lower())
        if loc is None:
            return Reply("Bish: place not found. Call 102 or go to the nearest hospital. "
                         "No tourniquet, no cutting.", "locate_failed", {"place": p.place})
        res = locate(self.ledger, self.facilities.values(), loc[0], loc[1], now,
                     self.locator_config, self.travel_time_fn)
        return Reply(format_sms(res), "locate", {"place": p.place})
