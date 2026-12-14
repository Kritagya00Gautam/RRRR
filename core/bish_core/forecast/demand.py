"""From bites to vials to stock targets (§13.7).

    E[vials] = bites x p_envenomed x p_presents_to_facility x vials_per_treated_case

Fix relative to the draft: if the bite forecast was trained on *facility
reported* counts (HMIS), those patients already reached a facility, so
``p_presents_to_facility`` must be 1. Applying it again would undercount vial
demand. Only apply it to *estimated true* (community) burden.

No clinical dose numbers are hard-coded: the caller supplies them from the
national guideline and local hospital records.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.stats import norm

DAYS_PER_MONTH = 30.4375


@dataclass(frozen=True)
class VialDemandParams:
    p_envenomed: float                 # share of bites that are envenomings needing antivenom
    vials_per_treated_case: float      # mean vials per treated case (guideline + local records)
    p_presents_to_facility: float = 1.0
    bites_basis: Literal["facility_reported", "estimated_true"] = "facility_reported"

    def __post_init__(self) -> None:
        for name in ("p_envenomed", "p_presents_to_facility"):
            v = getattr(self, name)
            if not 0 <= v <= 1:
                raise ValueError(f"{name} must be in [0, 1]")
        if self.vials_per_treated_case <= 0:
            raise ValueError("vials_per_treated_case must be > 0")

    @property
    def multiplier(self) -> float:
        presents = 1.0 if self.bites_basis == "facility_reported" else self.p_presents_to_facility
        return self.p_envenomed * presents * self.vials_per_treated_case


def vial_demand(bites, params: VialDemandParams) -> np.ndarray:
    """Works on means or on any quantile (the mapping is linear and monotone)."""
    return np.asarray(bites, float) * params.multiplier


def service_z(service_level: float) -> float:
    return float(norm.ppf(service_level))


@dataclass(frozen=True)
class StockTarget:
    safety_stock: float
    reorder_point: float
    p90_over_lead_time: float


def safety_stock(monthly_mean: float, monthly_sd: float, lead_time_days: float,
                 service_level: float = 0.95, monthly_p90: float | None = None) -> StockTarget:
    """SS = z * sigma_daily * sqrt(LT_days);  ROP = mean_daily * LT_days + SS.

    Monthly figures are converted to daily (assuming independent days) so the
    units of sigma and lead time always match. ``p90_over_lead_time`` is the
    simpler alternative from the spec: P90 monthly demand scaled to the lead time.
    """
    if lead_time_days <= 0:
        raise ValueError("lead_time_days must be > 0")
    mu_d = monthly_mean / DAYS_PER_MONTH
    sd_d = monthly_sd / math.sqrt(DAYS_PER_MONTH)
    ss = service_z(service_level) * sd_d * math.sqrt(lead_time_days)
    rop = mu_d * lead_time_days + ss
    p90 = (monthly_p90 if monthly_p90 is not None else monthly_mean + 1.2816 * monthly_sd)
    return StockTarget(round(ss, 1), round(rop, 1), round(p90 * lead_time_days / DAYS_PER_MONTH, 1))


def demand_sd_from_quantiles(p10, p90) -> np.ndarray:
    """Approximate sd from a P10–P90 band (normal approximation: width = 2.563 sd)."""
    return (np.asarray(p90, float) - np.asarray(p10, float)) / 2.5631
