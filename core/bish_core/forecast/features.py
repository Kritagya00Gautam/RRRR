"""Leak-free feature engineering for a district x month panel (§13.3).

Input panel columns
-------------------
Required: ``district``, ``date`` (month start), ``bites`` (NaN for future
months), ``population``.
Optional dynamic (observed monthly; only ever used *lagged*):
``rain_mm``, ``temp_mean_c``, ``humidity``, ``ndvi``, ``flood_frac``.
Optional calendar (known in advance, used for the target month):
``paddy_transplant``, ``harvest``.
Optional static: ``elevation_m``, ``pct_cropland``, ``pct_forest``,
``pct_terai``, ``access_min``, ``province``, ``lat``, ``lon``.

Leakage rules
-------------
* Every dynamic feature for target month t uses data from month t-h or
  earlier, where h = forecast horizon (default 1).
* Rainfall anomalies are measured against the district's climatology from
  *previous years only* (expanding mean), not the full-sample mean.
* No target encoding of districts (a classic leak); static covariates carry
  the between-district signal.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DYNAMIC = ["rain_mm", "temp_mean_c", "humidity", "ndvi", "flood_frac"]
CALENDAR = ["paddy_transplant", "harvest"]
STATIC = ["elevation_m", "pct_cropland", "pct_forest", "pct_terai", "access_min", "lat", "lon"]


def _check(panel: pd.DataFrame) -> pd.DataFrame:
    missing = {"district", "date", "bites", "population"} - set(panel.columns)
    if missing:
        raise ValueError(f"panel is missing columns: {sorted(missing)}")
    df = panel.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.to_period("M").dt.to_timestamp()
    if df.duplicated(["district", "date"]).any():
        raise ValueError("duplicate district x month rows")
    return df.sort_values(["district", "date"]).reset_index(drop=True)


def extend_panel(panel: pd.DataFrame, months: int) -> pd.DataFrame:
    """Append ``months`` future rows per district with unknown targets/dynamics.

    Calendar flags are copied from the same month of the previous year and
    static columns are carried forward.
    """
    df = _check(panel)
    last = df["date"].max()
    rows = []
    for d, g in df.groupby("district"):
        g = g.set_index("date")
        tail = g.iloc[-1]
        for k in range(1, months + 1):
            dt = last + pd.DateOffset(months=k)
            r = {"district": d, "date": dt, "bites": np.nan, "population": tail["population"]}
            for c in STATIC + ["province"]:
                if c in g.columns:
                    r[c] = tail[c]
            for c in CALENDAR:
                if c in g.columns:
                    prev = dt - pd.DateOffset(years=1)
                    r[c] = g[c].get(prev, np.nan)
            rows.append(r)
    return pd.concat([df, pd.DataFrame(rows)], ignore_index=True).sort_values(
        ["district", "date"]).reset_index(drop=True)


def build_features(panel: pd.DataFrame, horizon: int = 1) -> pd.DataFrame:
    if horizon < 1 or horizon > 12:
        raise ValueError("horizon must be 1..12 months")
    df = _check(panel)
    h = horizon
    g = df.groupby("district", sort=False)

    m = df["date"].dt.month
    df["month"] = m
    df["month_sin"] = np.sin(2 * np.pi * m / 12)
    df["month_cos"] = np.cos(2 * np.pi * m / 12)
    df["is_monsoon"] = m.between(6, 9).astype(int)
    df["log_pop"] = np.log(df["population"].astype(float))
    df["year"] = df["date"].dt.year

    # --- dynamic covariates, lagged by >= horizon
    for c in DYNAMIC:
        if c not in df.columns:
            continue
        for k in (h, h + 1, h + 2):
            df[f"{c}_lag{k}"] = g[c].shift(k)
    if "rain_mm" in df.columns:
        lag = g["rain_mm"].shift(h)
        df["rain_cum3"] = lag.groupby(df["district"]).transform(lambda s: s.rolling(3, min_periods=1).sum())
        df["rain_cum6"] = lag.groupby(df["district"]).transform(lambda s: s.rolling(6, min_periods=1).sum())
        # anomaly of the lagged month vs that calendar month's climatology from PRIOR years only
        lag_month = (df["date"] - pd.DateOffset(months=h)).dt.month
        tmp = pd.DataFrame({"district": df["district"], "lm": lag_month, "v": lag})
        clim = tmp.groupby(["district", "lm"])["v"].transform(lambda s: s.shift(1).expanding().mean())
        df["rain_anom"] = lag - clim

    # --- history of the target, lagged by >= horizon
    df["bites_lag12"] = g["bites"].shift(12) if h <= 12 else np.nan
    same = [g["bites"].shift(12 * k) for k in (1, 2, 3)]
    df["bites_same_month_mean3y"] = pd.concat(same, axis=1).mean(axis=1, skipna=True)
    df[f"bites_lag{h}"] = g["bites"].shift(h)
    rate = df["bites"] / df["population"] * 1e5
    df["rate_trailing12"] = (rate.groupby(df["district"]).shift(h)
                             .groupby(df["district"]).transform(lambda s: s.rolling(12, min_periods=6).mean()))
    df.attrs["horizon"] = h
    return df


def feature_columns(feats: pd.DataFrame) -> list[str]:
    h = feats.attrs.get("horizon", 1)
    cols = ["month_sin", "month_cos", "is_monsoon", "log_pop",
            "bites_lag12", "bites_same_month_mean3y", f"bites_lag{h}", "rate_trailing12",
            "rain_cum3", "rain_cum6", "rain_anom"]
    cols += [c for c in feats.columns if any(c.startswith(f"{d}_lag") for d in DYNAMIC)]
    cols += [c for c in CALENDAR + STATIC if c in feats.columns]
    seen, out = set(), []
    for c in cols:
        if c in feats.columns and c not in seen:
            seen.add(c)
            out.append(c)
    return out
