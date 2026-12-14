"""Expiry-risk engine (description.md §10.2, Journey D).

For each facility and product, batches are consumed FEFO against the forecast
demand. Whatever is still unused on a batch's expiry date is ``surplus_at_risk``.
That surplus is offered to the redistribution engine as supply, but never so
much that the donor drops below its minimum emergency reserve.

Fix relative to the draft: alerts fire when a 90/60/30-day threshold is
*crossed* and not yet alerted, instead of only on the exact day, so a skipped
daily job never silently loses an alert.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable, Iterable

from .domain import Facility
from .ledger import Ledger

THRESHOLDS = (90, 60, 30)
RISK_HORIZON_DAYS = 120

# demand_fn(facility_id, product_code, start, end) -> expected vials used in [start, end)
DemandFn = Callable[[str, str, date, date], float]


@dataclass(frozen=True)
class ExpiryRisk:
    facility_id: str
    batch_id: str
    product_code: str
    expiry_date: date | None
    days_left: int | None
    usable: int
    expected_use: float
    surplus_at_risk: int
    transferable: int
    threshold: int | None
    status: str  # "at_risk" | "threshold" | "expired" | "unknown_expiry"

    @property
    def alert_key(self) -> tuple:
        return (self.facility_id, self.batch_id, self.status, self.threshold)


def _threshold_for(days_left: int) -> int | None:
    crossed = [t for t in THRESHOLDS if days_left <= t]
    return min(crossed) if crossed else None


def scan(
    ledger: Ledger,
    facilities: Iterable[Facility],
    now: datetime,
    demand_fn: DemandFn,
    already_alerted: set[tuple] | None = None,
) -> list[ExpiryRisk]:
    already_alerted = already_alerted if already_alerted is not None else set()
    today = now.date()
    risks: list[ExpiryRisk] = []
    cat = ledger.catalog

    for fac in facilities:
        st = ledger.state(fac.id, now)
        products = {cat.batches[b].product_code for b in st.balances}
        for prod in sorted(products):
            total_usable = st.usable(cat, prod, today)
            transferable_left = max(0, total_usable - fac.min_reserve_vials)
            consumed = 0.0

            # expired stock: quarantined for a regulator decision, never usable
            for bid, bal in st.balances.items():
                b = cat.batches[bid]
                if b.product_code == prod and b.is_expired(today) and bal.usable + bal.reserved > 0:
                    risks.append(ExpiryRisk(fac.id, bid, prod, b.expiry_date, b.days_to_expiry(today),
                                            bal.usable + bal.reserved, 0.0, bal.usable + bal.reserved,
                                            0, None, "expired"))

            for b, qty in st.usable_batches(cat, prod, today):
                if b.expiry_date is None:
                    risks.append(ExpiryRisk(fac.id, b.id, prod, None, None, qty, 0.0, 0, 0, None,
                                            "unknown_expiry"))
                    continue
                days_left = (b.expiry_date - today).days
                demand_until = max(0.0, demand_fn(fac.id, prod, today, b.expiry_date))
                use_b = min(float(qty), max(0.0, demand_until - consumed))
                consumed += use_b
                surplus = int(round(qty - use_b))
                transferable = min(surplus, transferable_left)
                transferable_left -= transferable

                threshold = _threshold_for(days_left)
                if threshold is not None:
                    status = "threshold"
                elif surplus > 0 and days_left < RISK_HORIZON_DAYS:
                    status = "at_risk"
                else:
                    continue
                risks.append(ExpiryRisk(fac.id, b.id, prod, b.expiry_date, days_left, qty,
                                        round(use_b, 1), surplus, transferable, threshold, status))

    fresh = [r for r in risks if r.alert_key not in already_alerted]
    already_alerted.update(r.alert_key for r in fresh)
    return fresh


def value_at_risk(risks: Iterable[ExpiryRisk], price_per_vial: dict[str, float]) -> float:
    """Money tied up in vials expected to expire unused ("NPR value at risk")."""
    return sum(r.surplus_at_risk * price_per_vial.get(r.product_code, 0.0) for r in risks)
