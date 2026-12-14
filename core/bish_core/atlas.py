"""Burden atlas: which places have the highest rates (description.md §13.8).

All rate functions take a pandas DataFrame with one row per district (or
district x period) and return new columns, leaving the input untouched.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm

from .geo import haversine_km

PER = 100_000


def rates(df: pd.DataFrame, bites: str = "bites", deaths: str = "deaths",
          population: str = "population") -> pd.DataFrame:
    out = df.copy()
    pop = out[population].astype(float)
    out["incidence_per_100k"] = out[bites] / pop * PER
    out["mortality_per_100k"] = out[deaths] / pop * PER
    # CFR is undefined with zero bites; high CFR = treatment not reaching people
    out["cfr"] = np.where(out[bites] > 0, out[deaths] / out[bites].where(out[bites] > 0), np.nan)
    return out


def true_burden_range(reported, factor_low: float, factor_high: float) -> tuple[np.ndarray, np.ndarray]:
    """Reported counts are an undercount: return (low, high) estimated true burden.

    Always shown as a range, never a point (§13.6).
    """
    r = np.asarray(reported, dtype=float)
    if not 1 <= factor_low <= factor_high:
        raise ValueError("need 1 <= factor_low <= factor_high")
    return r * factor_low, r * factor_high


def distance_band_weights(lats, lons, band_km: float) -> np.ndarray:
    lats, lons = np.asarray(lats, float), np.asarray(lons, float)
    n = len(lats)
    w = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i == j or haversine_km(lats[i], lons[i], lats[j], lons[j]) <= band_km:
                w[i, j] = 1.0
    return w


def getis_ord_gi_star(values, weights: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Getis-Ord Gi* z-scores and two-sided p-values (self included in the neighbourhood).

    z > 1.96 is a significant hot spot at 95 %, z < -1.96 a cold spot.
    """
    x = np.asarray(values, dtype=float)
    n = x.size
    w = np.asarray(weights, dtype=float)
    xbar = x.mean()
    s = np.sqrt((x ** 2).mean() - xbar ** 2)
    sw = w.sum(axis=1)
    sw2 = (w ** 2).sum(axis=1)
    num = w @ x - xbar * sw
    den = s * np.sqrt((n * sw2 - sw ** 2) / (n - 1))
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(den > 0, num / den, 0.0)
    p = 2 * (1 - norm.cdf(np.abs(z)))
    return z, p


def hotspots(df: pd.DataFrame, value: str, band_km: float = 80.0,
             lat: str = "lat", lon: str = "lon", alpha: float = 0.05) -> pd.DataFrame:
    out = df.copy()
    w = distance_band_weights(out[lat], out[lon], band_km)
    z, p = getis_ord_gi_star(out[value].fillna(0), w)
    out["gi_z"], out["gi_p"] = z, p
    out["hotspot"] = np.select([(p < alpha) & (z > 0), (p < alpha) & (z < 0)], ["hot", "cold"], "none")
    return out


def coverage_gap(population, travel_minutes, threshold_min: float = 6 * 60) -> float:
    """Share of population farther than the threshold from verified stock (WHO 4–6 h target)."""
    pop = np.asarray(population, float)
    t = np.asarray(travel_minutes, float)
    far = np.where(np.isnan(t), True, t > threshold_min)
    return float(pop[far].sum() / pop.sum()) if pop.sum() else 0.0


def stock_coverage(usable_vials, demand_p50_next_90d) -> np.ndarray:
    u, d = np.asarray(usable_vials, float), np.asarray(demand_p50_next_90d, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(d > 0, u / d, np.inf)


def priority_index(df: pd.DataFrame, demand_p90: str = "vials_p90", coverage: str = "stock_coverage",
                   cfr: str = "cfr", population: str = "population") -> pd.Series:
    """forecast P90 demand x (1 - capped coverage) x CFR x population, min-max scaled to 0..1.

    Each factor is rank-normalised first so one huge district cannot dominate.
    """
    gap = 1 - df[coverage].clip(upper=1).fillna(0)
    parts = [df[demand_p90].rank(pct=True), gap, df[cfr].fillna(df[cfr].median()).rank(pct=True),
             df[population].rank(pct=True)]
    raw = parts[0] * parts[1] * parts[2] * parts[3]
    rng = raw.max() - raw.min()
    return (raw - raw.min()) / rng if rng > 0 else raw * 0
