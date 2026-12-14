"""Cold-chain rules (description.md §10.3).

Liquid antivenom: 2–8 °C, never frozen. Lyophilised: below 25 °C.
A ``TEMP FAIL`` SMS or an out-of-range logger reading auto-quarantines the
affected stock pending human review. Nothing is destroyed automatically.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

from .domain import DataSource, Formulation
from .ledger import Ledger, StockEvent

RANGES = {
    Formulation.LIQUID: (2.0, 8.0),
    Formulation.LYOPHILISED: (-50.0, 25.0),
}
# a single spike shorter than this is tolerated (door opened, logger jitter)
EXCURSION_TOLERANCE = timedelta(minutes=30)


@dataclass(frozen=True)
class Reading:
    at: datetime
    temp_c: float


@dataclass(frozen=True)
class Breach:
    formulation: Formulation
    start: datetime
    end: datetime
    min_c: float
    max_c: float
    frozen: bool

    @property
    def duration(self) -> timedelta:
        return self.end - self.start


def in_range(temp_c: float, formulation: Formulation) -> bool:
    lo, hi = RANGES[formulation]
    return lo <= temp_c <= hi


def find_breaches(readings: Iterable[Reading], formulation: Formulation,
                  tolerance: timedelta = EXCURSION_TOLERANCE) -> list[Breach]:
    """Group consecutive out-of-range readings into excursions.

    Any freezing reading for liquid product is a breach regardless of duration.
    """
    rs = sorted(readings, key=lambda r: r.at)
    breaches: list[Breach] = []
    run: list[Reading] = []

    def close(run: list[Reading]) -> None:
        if not run:
            return
        temps = [r.temp_c for r in run]
        frozen = formulation is Formulation.LIQUID and min(temps) <= 0.0
        b = Breach(formulation, run[0].at, run[-1].at, min(temps), max(temps), frozen)
        if frozen or b.duration >= tolerance:
            breaches.append(b)

    for r in rs:
        if in_range(r.temp_c, formulation):
            close(run)
            run = []
        else:
            run.append(r)
    close(run)
    return breaches


def handle_temp_report(ledger: Ledger, facility_id: str, ok: bool, now: datetime,
                       data_source: DataSource = DataSource.REAL,
                       channel: str = "sms") -> list[StockEvent]:
    """``TEMP FAIL`` quarantines all usable liquid stock. ``TEMP OK`` changes nothing."""
    if ok:
        return []
    return ledger.quarantine_formulation(facility_id, Formulation.LIQUID, now,
                                         reason="TEMP FAIL reported", data_source=data_source,
                                         channel=channel)


def handle_logger(ledger: Ledger, facility_id: str, readings: Iterable[Reading], now: datetime,
                  data_source: DataSource = DataSource.REAL) -> tuple[list[Breach], list[StockEvent]]:
    readings = list(readings)
    breaches: list[Breach] = []
    events: list[StockEvent] = []
    for form in (Formulation.LIQUID, Formulation.LYOPHILISED):
        found = find_breaches(readings, form)
        if found:
            breaches.extend(found)
            events.extend(ledger.quarantine_formulation(
                facility_id, form, now,
                reason=f"logger breach {found[0].min_c:.1f}-{found[0].max_c:.1f}C",
                data_source=data_source))
    return breaches, events
