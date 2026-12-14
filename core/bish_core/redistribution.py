"""Redistribution engine: "smart reverse pooling" (description.md §12).

Three modes
-----------
* :func:`emergency`         minutes–hours, greedy by road time then earliest expiry.
* :func:`expiry_prevention` weeks, matches at-risk surplus to forecast need.
* :func:`pre_season_plan`   months, min-cost-flow MILP (scipy ``milp``) on P90 demand.

Hard rules in every mode:
* a donor never drops below its ``min_reserve_vials``;
* liquid product only goes to facilities with a 2–8 °C cold chain;
* donors must have fresh data (<= 72 h) because stale stock may not exist;
* no cross-border moves (facilities are assumed to share one country).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Callable, Iterable

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from .domain import Facility, Product, STALE_HOURS, hours_since
from .expiry import ExpiryRisk
from .geo import fallback_minutes, haversine_km
from .ledger import Ledger

# road_time_fn(from_facility, to_facility) -> minutes
RoadTimeFn = Callable[[Facility, Facility], float]
# demand_fn(facility_id, product_code, start, end) -> vials (use the P90 forecast here)
DemandFn = Callable[[str, str, date, date], float]


def default_road_time(a: Facility, b: Facility) -> float:
    return fallback_minutes(haversine_km(a.lat, a.lon, b.lat, b.lon))


@dataclass(frozen=True)
class TransferProposal:
    donor_id: str
    receiver_id: str
    product_code: str
    qty: int
    eta_min: float
    reason: str                      # "emergency" | "expiry_prevention" | "pre_season"
    batch_id: str | None = None
    batch_expiry: date | None = None
    confirm_code: str = ""


@dataclass
class Plan:
    proposals: list[TransferProposal] = field(default_factory=list)
    shortfall: dict[str, int] = field(default_factory=dict)   # receiver_id -> unmet vials
    notes: list[str] = field(default_factory=list)

    @property
    def total_moved(self) -> int:
        return sum(p.qty for p in self.proposals)


def _confirm_code(rng: random.Random) -> str:
    return f"{rng.randint(1000, 9999)}"


def compatible(donor_product: Product, requested: Product) -> bool:
    """Donor product works if it is the same or covers every species the requested one does."""
    return donor_product.code == requested.code or donor_product.covers(requested.target_species)


def donor_capacity(ledger: Ledger, fac: Facility, product_code: str, now: datetime) -> int:
    st = ledger.state(fac.id, now)
    return max(0, st.usable(ledger.catalog, product_code, now.date()) - fac.min_reserve_vials)


# ------------------------------------------------------------------ emergency

def emergency(
    ledger: Ledger,
    facilities: Iterable[Facility],
    receiver_id: str,
    qty: int,
    product_code: str,
    now: datetime,
    road_time_fn: RoadTimeFn = default_road_time,
    max_eta_min: float = 8 * 60,
    seed: int | None = None,
) -> Plan:
    rng = random.Random(seed)
    facs = {f.id: f for f in facilities}
    recv = facs[receiver_id]
    cat = ledger.catalog
    requested = cat.products[product_code]
    plan = Plan()
    today = now.date()

    options = []  # (eta, expiry, donor, batch, qty_available)
    for donor in facs.values():
        if donor.id == receiver_id:
            continue
        st = ledger.state(donor.id, now)
        if hours_since(st.last_verified_at, now) > STALE_HOURS:
            continue
        eta = road_time_fn(donor, recv)
        if eta > max_eta_min:
            continue
        prods = [p.code for p in cat.products.values() if compatible(p, requested) and recv.can_store(p)]
        # the reserve is facility-level: subtract it once across all compatible products
        cap = max(0, sum(st.usable(cat, p, today) for p in prods) - donor.min_reserve_vials)
        if cap == 0:
            continue
        arrival = (now + timedelta(minutes=eta)).date()
        batches = sorted(
            (bn for p in prods for bn in st.usable_batches(cat, p, today)),
            key=lambda bn: (bn[0].expiry_date or date.max, bn[0].id))
        for b, n in batches:
            if b.expiry_date is not None and b.expiry_date <= arrival:
                continue
            take = min(n, cap)
            if take > 0:
                options.append((eta, b.expiry_date or date.max, donor, b, take))
                cap -= take

    # nearest donor first, then near-expiry batches first (use them before they expire)
    options.sort(key=lambda o: (o[0], o[1], o[2].id))
    left = qty
    for eta, _, donor, b, n in options:
        if left == 0:
            break
        take = min(n, left)
        plan.proposals.append(TransferProposal(
            donor.id, receiver_id, b.product_code, take, round(eta, 1), "emergency",
            b.id, b.expiry_date, _confirm_code(rng)))
        left -= take
    if left:
        plan.shortfall[receiver_id] = left
        plan.notes.append(f"Could not source {left} vials within {max_eta_min:.0f} min; escalate to provincial store.")
    return plan


def donor_sms(p: TransferProposal, receiver_name: str) -> str:
    return f"Bish: send {p.qty} vials {p.product_code} to {receiver_name}. Reply OK {p.confirm_code} to confirm."


# ------------------------------------------------------------------ expiry prevention

def expiry_prevention(
    ledger: Ledger,
    facilities: Iterable[Facility],
    risks: Iterable[ExpiryRisk],
    now: datetime,
    demand_p90_fn: DemandFn,
    road_time_fn: RoadTimeFn = default_road_time,
    horizon_days: int = 90,
    min_days_left_on_arrival: int = 14,
) -> Plan:
    facs = {f.id: f for f in facilities}
    cat = ledger.catalog
    today = now.date()
    plan = Plan()
    remaining_need: dict[tuple[str, str], float] = {}

    def need(fid: str, prod: str, until: date) -> float:
        key = (fid, prod)
        if key not in remaining_need:
            st = ledger.state(fid, now)
            end = min(until, today + timedelta(days=horizon_days))
            demand = demand_p90_fn(fid, prod, today, end)
            remaining_need[key] = max(0.0, demand + facs[fid].min_reserve_vials - st.usable(cat, prod, today))
        return remaining_need[key]

    supply = sorted((r for r in risks if r.transferable > 0 and r.expiry_date),
                    key=lambda r: r.expiry_date)
    for r in supply:
        donor = facs.get(r.facility_id)
        if donor is None:
            continue
        product = cat.products[r.product_code]
        left = r.transferable
        receivers = sorted(
            (f for f in facs.values() if f.id != donor.id and f.can_store(product)),
            key=lambda f: road_time_fn(donor, f))
        for f in receivers:
            if left == 0:
                break
            eta = road_time_fn(donor, f)
            arrival = now + timedelta(minutes=eta)
            if (r.expiry_date - arrival.date()).days < min_days_left_on_arrival:
                continue
            # receiver must be able to use it before expiry
            n = int(min(left, math.floor(need(f.id, r.product_code, r.expiry_date))))
            if n <= 0:
                continue
            plan.proposals.append(TransferProposal(
                donor.id, f.id, r.product_code, n, round(eta, 1), "expiry_prevention",
                r.batch_id, r.expiry_date))
            remaining_need[(f.id, r.product_code)] -= n
            left -= n
        if left:
            plan.notes.append(f"{left} vials of {r.batch_id} at {donor.id} have no receiver; consider a provincial store.")
    return plan


# ------------------------------------------------------------------ pre-season optimisation

@dataclass(frozen=True)
class SeasonNeed:
    facility_id: str
    usable: int
    need_p90: float   # forecast vials over the season / lead time


def pre_season_plan(
    facilities: Iterable[Facility],
    needs: Iterable[SeasonNeed],
    product: Product,
    road_time_fn: RoadTimeFn = default_road_time,
    shortfall_penalty: float | None = None,
    expiring_credit: dict[str, float] | None = None,
    max_eta_min: float = 12 * 60,
) -> Plan:
    """Min-cost flow as a MILP::

        min  sum c_ij x_ij  -  sum credit_i x_ij  +  lambda * sum s_j
        s.t. sum_j x_ij <= supply_i            (donor keeps reserve + own P90 need)
             sum_i x_ij + s_j >= deficit_j
             sum_i x_ij <= deficit_j           (no over-shipping)
             x_ij integer >= 0, s_j >= 0

    ``expiring_credit`` (minutes per vial) nudges the solver to move stock from
    donors whose batches are close to expiry.
    """
    facs = {f.id: f for f in facilities}
    needs = {n.facility_id: n for n in needs}
    credit = expiring_credit or {}
    supply, deficit = {}, {}
    for fid, n in needs.items():
        f = facs[fid]
        keep = f.min_reserve_vials + math.ceil(n.need_p90)
        if n.usable > keep:
            supply[fid] = n.usable - keep
        elif n.usable < keep and f.can_store(product):
            deficit[fid] = keep - n.usable

    plan = Plan()
    if not deficit:
        plan.notes.append("No facility is below its P90 target.")
        return plan
    if not supply:
        plan.shortfall = dict(deficit)
        plan.notes.append("No surplus anywhere: national procurement needed.")
        return plan

    pairs = []
    for i in supply:
        for j in deficit:
            t = road_time_fn(facs[i], facs[j])
            if t <= max_eta_min:
                pairs.append((i, j, t))
    donors, recvs = list(supply), list(deficit)
    nx, ns = len(pairs), len(recvs)
    max_cost = max((t for *_, t in pairs), default=1.0)
    lam = shortfall_penalty if shortfall_penalty is not None else 10 * max_cost + 1

    c = np.array([t - credit.get(i, 0.0) for i, _, t in pairs] + [lam] * ns)
    rows, lo, hi = [], [], []
    for i in donors:
        rows.append([1.0 if p[0] == i else 0.0 for p in pairs] + [0.0] * ns)
        lo.append(0.0)
        hi.append(supply[i])
    for k, j in enumerate(recvs):
        inflow = [1.0 if p[1] == j else 0.0 for p in pairs]
        rows.append(inflow + [1.0 if kk == k else 0.0 for kk in range(ns)])
        lo.append(deficit[j])
        hi.append(np.inf)
        rows.append(inflow + [0.0] * ns)
        lo.append(0.0)
        hi.append(deficit[j])

    res = milp(
        c,
        constraints=LinearConstraint(np.array(rows), lo, hi),
        integrality=np.array([1] * nx + [0] * ns),
        bounds=Bounds(np.zeros(nx + ns), np.full(nx + ns, np.inf)),
    )
    if not res.success:
        plan.notes.append(f"Optimiser failed: {res.message}")
        return plan

    x = np.round(res.x).astype(int)
    for k, (i, j, t) in enumerate(pairs):
        if x[k] > 0:
            plan.proposals.append(TransferProposal(i, j, product.code, int(x[k]), round(t, 1), "pre_season"))
    for k, j in enumerate(recvs):
        short = int(math.ceil(res.x[nx + k] - 1e-6))
        if short > 0:
            plan.shortfall[j] = short
    if plan.shortfall:
        plan.notes.append(f"Unmet P90 need of {sum(plan.shortfall.values())} vials: request procurement.")
    return plan
