"""Emergency antivenom locator (description.md §11).

Only facilities with *verified* usable stock (non-expired, non-quarantined,
non-reserved, at least one initial course, product covering the region's
species, data <= 72 h old, currently open) are shown as "has antivenom".
Facilities with older data are listed separately as "call first".
The nearest facility of any kind is always returned for stabilisation/referral.

Ranking (lower is better)::

    score = ETA_min * (1 + alpha * staleness) + beta * lacks_critical_capability

``staleness`` = hours since verification / 72, capped at 1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterable

from .domain import DataSource, Facility, Freshness, freshness_of, hours_since, STALE_HOURS
from .geo import fallback_minutes, haversine_km
from .ledger import Ledger
from .sms import fit_one_segment

# travel_time_fn(lat, lon, facility) -> minutes by road, or None if unroutable
TravelTimeFn = Callable[[float, float, Facility], "float | None"]


@dataclass(frozen=True)
class LocatorConfig:
    min_initial_course: int = 10          # from the national guideline; configurable
    required_species: frozenset[str] = frozenset()
    alpha: float = 0.5
    beta_min: float = 30.0                # penalty for no ventilator on suspected neurotoxic bite
    prefilter_km: float = 150.0
    top_n: int = 3


@dataclass(frozen=True)
class Match:
    facility: Facility
    eta_min: float
    usable_vials: int
    freshness: Freshness
    hours_since_verified: float
    score: float
    data_source: DataSource
    products: tuple[str, ...]


@dataclass
class LocatorResult:
    verified: list[Match] = field(default_factory=list)
    unconfirmed: list[Match] = field(default_factory=list)
    nearest_any: Match | None = None
    warnings: list[str] = field(default_factory=list)


FIRST_AID = (
    "Keep still, immobilise the limb, remove rings/tight items, go to hospital fast. "
    "NO tourniquet, cutting, sucking, ice, herbs or waiting for a healer."
)


def _facility_source(ledger: Ledger, facility_id: str) -> DataSource:
    srcs = {e.data_source for e in ledger.events(facility_id)}
    return DataSource.SIMULATED if DataSource.SIMULATED in srcs else DataSource.REAL


def locate(
    ledger: Ledger,
    facilities: Iterable[Facility],
    lat: float,
    lon: float,
    now: datetime,
    config: LocatorConfig = LocatorConfig(),
    travel_time_fn: TravelTimeFn | None = None,
    neurotoxic_hint: bool = False,
) -> LocatorResult:
    res = LocatorResult()
    cat = ledger.catalog
    today = now.date()
    used_fallback = False
    eligible_products = [
        p.code for p in cat.products.values()
        if not config.required_species or p.covers(config.required_species)
    ]

    candidates: list[Match] = []
    for fac in facilities:
        km = haversine_km(lat, lon, fac.lat, fac.lon)
        if km > config.prefilter_km:
            continue
        eta = None
        if travel_time_fn is not None:
            try:
                eta = travel_time_fn(lat, lon, fac)
            except Exception:  # routing outage -> degrade gracefully
                eta = None
        if eta is None:
            eta = fallback_minutes(km)
            used_fallback = True

        st = ledger.state(fac.id, now)
        usable = sum(st.usable(cat, p, today) for p in eligible_products)
        prods = tuple(p for p in eligible_products if st.usable(cat, p, today) > 0)
        hrs = hours_since(st.last_verified_at, now)
        fresh = freshness_of(st.last_verified_at, now)
        staleness = min(1.0, hrs / STALE_HOURS) if hrs != float("inf") else 1.0
        lacks = neurotoxic_hint and not fac.has_ventilator
        score = eta * (1 + config.alpha * staleness) + (config.beta_min if lacks else 0.0)
        m = Match(fac, round(eta, 1), usable, fresh, hrs, round(score, 2),
                  _facility_source(ledger, fac.id), prods)

        if res.nearest_any is None or m.eta_min < res.nearest_any.eta_min:
            res.nearest_any = m
        if not fac.is_open(now) or usable < config.min_initial_course:
            continue
        candidates.append(m)

    verified = [m for m in candidates if m.freshness in (Freshness.VERIFIED, Freshness.RECENT)]
    unconfirmed = [m for m in candidates if m.freshness in (Freshness.STALE, Freshness.UNKNOWN)]
    res.verified = sorted(verified, key=lambda m: (m.score, m.eta_min))[: config.top_n]
    res.unconfirmed = sorted(unconfirmed, key=lambda m: m.eta_min)[: config.top_n]

    if used_fallback:
        res.warnings.append("Road routing unavailable: travel times estimated from straight-line distance.")
    if not res.verified:
        res.warnings.append("No verified antivenom stock found nearby. Call ahead or call 102.")
    if any(m.data_source is DataSource.SIMULATED for m in res.verified + res.unconfirmed):
        res.warnings.append("SIMULATED stock data shown.")
    return res


def _ago(hours: float) -> str:
    if hours == float("inf"):
        return "never"
    return f"{int(hours)}h ago" if hours >= 1 else "<1h ago"


def format_sms(result: LocatorResult) -> str:
    """One-segment SMS reply (<= 160 GSM chars)."""
    parts = []
    for m in result.verified[:2]:
        parts.append(f"{m.facility.name} {m.eta_min:.0f}min {m.usable_vials} vials ({_ago(m.hours_since_verified)})"
                     + (f" {m.facility.phone}" if m.facility.phone else ""))
    if not parts:
        if result.unconfirmed:
            m = result.unconfirmed[0]
            parts.append(f"Unconfirmed: {m.facility.name} {m.eta_min:.0f}min, call first")
        elif result.nearest_any:
            parts.append(f"No verified stock. Nearest: {result.nearest_any.facility.name} "
                         f"{result.nearest_any.eta_min:.0f}min. Call 102")
    sim = " (SIM)" if "SIMULATED stock data shown." in result.warnings else ""
    msg = "BISH: " + ". ".join(parts) + ". No tourniquet, no cutting. Go now." + sim
    if len(msg) > 160:
        msg = "BISH: " + ". ".join(parts[:1]) + ". No tourniquet. Go now." + sim
    return fit_one_segment(msg)
