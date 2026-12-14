"""Outgoing SMS through a gateway adapter (description.md §5.2: adapter pattern).

``OutboxGateway`` records messages (dev/demo). Real adapters (Sparrow SMS,
Aakash SMS, Twilio, Africa's Talking) implement the same ``send`` method so
business logic never changes per country.
"""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timedelta
from typing import Protocol

log = logging.getLogger("bish.sms")


class SmsGateway(Protocol):
    def send(self, to: str, text: str, at: datetime) -> None: ...


class OutboxGateway:
    def __init__(self, maxlen: int = 500):
        self.outbox: deque[dict] = deque(maxlen=maxlen)

    def send(self, to: str, text: str, at: datetime) -> None:
        self.outbox.appendleft({"to": to, "text": text, "at": at})
        log.info("SMS to %s: %s", to, text)


class Notifier:
    """De-duplicated alert sending: one message per (key, recipient) per window (§14.3 alert hygiene)."""

    def __init__(self, gateway: SmsGateway, window: timedelta = timedelta(hours=24)):
        self.gateway = gateway
        self.window = window
        self._sent: dict[tuple[str, str], datetime] = {}

    def notify(self, key: str, recipients: list[str], text: str, now: datetime) -> int:
        n = 0
        for r in recipients:
            last = self._sent.get((key, r))
            if last and now - last < self.window:
                continue
            self.gateway.send(r, text, now)
            self._sent[(key, r)] = now
            n += 1
        return n
