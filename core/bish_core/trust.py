"""Data trust: making "in stock" actually mean in stock (description.md §16)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from .ledger import EventType, Ledger, VERIFYING_EVENTS

ROBUST_Z_THRESHOLD = 3.5


def robust_z(values) -> np.ndarray:
    """Modified z-score (median / MAD). Robust to the outliers we are hunting for."""
    x = np.asarray(values, dtype=float)
    if x.size == 0:
        return x
    med = np.median(x)
    mad = np.median(np.abs(x - med))
    if mad == 0:
        mean_ad = np.mean(np.abs(x - med))
        if mean_ad == 0:
            return np.zeros_like(x)
        return (x - med) / (1.2533 * mean_ad)
    return 0.6745 * (x - med) / mad


def anomalies(values, threshold: float = ROBUST_Z_THRESHOLD) -> list[int]:
    z = robust_z(values)
    return [int(i) for i in np.flatnonzero(np.abs(z) > threshold)]


def reporting_rate(ledger: Ledger, facility_id: str, start: datetime, end: datetime,
                   interval: timedelta = timedelta(days=1)) -> float:
    """Share of expected reporting intervals that contain a verifying event."""
    n = max(1, int((end - start) / interval))
    hit = set()
    for e in ledger.events(facility_id):
        if e.type in VERIFYING_EVENTS and start <= e.occurred_at < end:
            hit.add(int((e.occurred_at - start) / interval))
    return len(hit) / n


def discrepancy_rate(ledger: Ledger, facility_id: str, as_of: datetime, tolerance: int = 0) -> float:
    """Share of physical counts that disagreed with the expected balance."""
    st = ledger.state(facility_id, as_of)
    counts = [e for e in ledger.events(facility_id)
              if e.type is EventType.COUNT and e.occurred_at <= as_of]
    if not counts:
        return 0.0
    bad = sum(1 for d in st.discrepancies if d.kind == "count_mismatch" and abs(d.diff) > tolerance)
    return bad / len(counts)


def usage_crosscheck(ledger: Ledger, facility_id: str, start: datetime, end: datetime,
                     doses_recorded: int) -> int:
    """USED events minus vials on case records for the same period (0 = consistent)."""
    used = sum(e.qty for e in ledger.events(facility_id)
               if e.type is EventType.USE and start <= e.occurred_at < end)
    return used - doses_recorded


@dataclass(frozen=True)
class Reliability:
    reporting_rate: float
    discrepancy_rate: float
    negative_feedback_rate: float

    @property
    def score(self) -> float:
        """0..1. Used to down-rank facilities in the locator and shown to officers."""
        return round(self.reporting_rate * (1 - self.discrepancy_rate) * (1 - self.negative_feedback_rate), 3)


def reliability(ledger: Ledger, facility_id: str, start: datetime, end: datetime,
                searches_shown: int = 0, didnt_have_it: int = 0) -> Reliability:
    neg = didnt_have_it / searches_shown if searches_shown else 0.0
    return Reliability(reporting_rate(ledger, facility_id, start, end),
                       discrepancy_rate(ledger, facility_id, end), min(1.0, neg))
