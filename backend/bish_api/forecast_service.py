"""Forecasts are computed offline/batch (description.md §5.2) and served from cache.

``start_background`` trains in a daemon thread at startup so the API is
available immediately; /forecast answers 503 until the first run finishes.
"""

from __future__ import annotations

import logging
import threading

import numpy as np
import pandas as pd

from bish_core.forecast.pipeline import run

from .state import utcnow

log = logging.getLogger("bish.forecast")

LABELS = {
    "rain_cum3": "3-month rainfall", "rain_cum6": "6-month rainfall", "rain_anom": "Rainfall anomaly",
    "paddy_transplant": "Paddy transplanting", "harvest": "Harvest season", "elevation_m": "Elevation",
    "pct_terai": "Share of Terai lowland", "pct_cropland": "Cropland share", "pct_forest": "Forest share",
    "month_sin": "Season", "month_cos": "Season", "is_monsoon": "Monsoon month",
    "bites_lag12": "Same month last year", "bites_same_month_mean3y": "3-year same-month average",
    "rate_trailing12": "Last 12 months' rate", "access_min": "Travel time to care", "log_pop": "Population",
}


def label(feature: str) -> str:
    if feature in LABELS:
        return LABELS[feature]
    for prefix, name in (("rain_mm_lag", "Rainfall"), ("temp_mean_c_lag", "Temperature"), ("ndvi_lag", "Vegetation (NDVI)"),
                         ("humidity_lag", "Humidity"), ("flood_frac_lag", "Flooding"), ("bites_lag", "Recent bites")):
        if feature.startswith(prefix):
            k = feature[len(prefix):]
            return f"{name} ({k} month{'s' if k != '1' else ''} ago)"
    return feature


MODEL_NAMES = {"xgboost": "XGBoost (Poisson + calibrated quantiles)", "poisson_glm": "Poisson GLM",
               "seasonal_naive": "Seasonal naive"}


def build_payload(state, fr) -> dict:
    panel = state.panel
    fc = fr.forecast
    last = panel["date"].max()
    hist_from = last - pd.DateOffset(months=23)
    districts = []
    for d, g in panel.groupby("district"):
        g = g.sort_values("date")
        recent = g[g["date"] >= hist_from]
        last12 = g[g["date"] > last - pd.DateOffset(months=12)]
        bites12, deaths12 = float(last12["bites"].sum()), float(last12.get("deaths", pd.Series([0])).sum())
        pop = float(g["population"].iloc[-1])
        series = [{"date": r.date.strftime("%Y-%m"), "actual": int(r.bites), "p10": None, "p50": None, "p90": None}
                  for r in recent.itertuples()]
        drivers = {}
        for r in fc[fc["district"] == d].sort_values("date").itertuples():
            ym = r.date.strftime("%Y-%m")
            series.append({"date": ym, "actual": None, "p10": float(r.bites_p10), "p50": float(r.bites_p50),
                           "p90": float(r.bites_p90)})
            if isinstance(getattr(r, "drivers", None), list):
                drivers[ym] = [[label(k), v] for k, v in r.drivers]
        districts.append({
            "name": d, "province": g["province"].iloc[-1] if "province" in g else None,
            "lat": float(g["lat"].iloc[-1]) if "lat" in g else None,
            "lon": float(g["lon"].iloc[-1]) if "lon" in g else None,
            "population": pop, "annualBites": bites12, "deaths": deaths12,
            "incidence": bites12 / pop * 1e5, "mortality": deaths12 / pop * 1e5,
            "cfr": deaths12 / bites12 if bites12 else None,
            "series": series, "drivers": drivers,
            "dataSource": str(g["data_source"].iloc[-1]) if "data_source" in g else "real",
        })
    lb = fr.leaderboard
    leaderboard = [{
        "model": MODEL_NAMES.get(m, m), "mae": round(float(r["mae"]), 2),
        "relMae": round(float(r.get("rel_mae_vs_naive", np.nan)), 3),
        "coverage": round(float(r["coverage_p10_p90"]), 3), "peak": round(float(r["peak_month_hit"]), 3),
    } for m, r in lb.iterrows()]
    return {"districts": districts, "leaderboard": leaderboard, "model": fr.chosen_model,
            "gatePassed": fr.gate_passed, "notes": fr.notes}


def compute(state) -> None:
    fs = state.forecast
    if state.panel is None:
        fs.status, fs.error = "unavailable", "No district panel loaded."
        return
    fs.status, fs.error = "running", None
    try:
        fr = run(state.panel, months=state.settings.forecast_months,
                 min_train_years=3, model_version=f"bish-{utcnow():%Y%m%d}")
        payload = build_payload(state, fr)
        with state.lock:
            fs.run, fs.payload, fs.computed_at, fs.status = fr, payload, utcnow(), "ready"
        log.info("Forecast ready: model=%s gate=%s", fr.chosen_model, fr.gate_passed)
    except Exception as e:  # keep serving the previous model (§13.9)
        log.exception("Forecast run failed")
        fs.status, fs.error = ("ready" if fs.payload else "failed"), str(e)


def start_background(state) -> threading.Thread:
    t = threading.Thread(target=compute, args=(state,), name="bish-forecast", daemon=True)
    t.start()
    return t
