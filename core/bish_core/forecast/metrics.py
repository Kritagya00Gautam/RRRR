"""Forecast evaluation metrics (§13.5)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def mae(y, p) -> float:
    return float(np.mean(np.abs(np.asarray(y, float) - np.asarray(p, float))))


def rmse(y, p) -> float:
    return float(np.sqrt(np.mean((np.asarray(y, float) - np.asarray(p, float)) ** 2)))


def poisson_deviance(y, mu) -> float:
    y = np.asarray(y, float)
    mu = np.clip(np.asarray(mu, float), 1e-9, None)
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(y > 0, y * np.log(y / mu), 0.0)
    return float(np.mean(2 * (term - (y - mu))))


def mase(y, p, insample_naive_mae: float) -> float:
    """MAE scaled by the in-sample seasonal-naive MAE (< 1 beats the naive baseline)."""
    return mae(y, p) / insample_naive_mae if insample_naive_mae > 0 else float("nan")


def relative_mae(y, p, naive) -> float:
    """MAE relative to the seasonal-naive forecast on the same test rows."""
    base = mae(y, naive)
    return mae(y, p) / base if base > 0 else float("nan")


def interval_coverage(y, lo, hi) -> float:
    y = np.asarray(y, float)
    return float(np.mean((y >= np.asarray(lo, float)) & (y <= np.asarray(hi, float))))


def peak_month_hit_rate(df: pd.DataFrame, pred: str = "mean", actual: str = "bites",
                        tolerance_months: int = 0) -> float:
    """Share of district-years where the predicted peak month matches the actual peak."""
    hits = []
    for _, g in df.groupby(["district", df["date"].dt.year]):
        if len(g) < 6 or g[actual].isna().all():
            continue
        pa = g.loc[g[actual].idxmax(), "date"].month
        pp = g.loc[g[pred].idxmax(), "date"].month
        hits.append(abs(pa - pp) <= tolerance_months)
    return float(np.mean(hits)) if hits else float("nan")


def evaluate_predictions(test: pd.DataFrame, pred: pd.DataFrame, naive: pd.Series | None = None,
                         insample_naive_mae: float | None = None) -> dict:
    y = test["bites"].to_numpy(float)
    out = {
        "n": int(len(y)),
        "mae": mae(y, pred["mean"]),
        "rmse": rmse(y, pred["mean"]),
        "poisson_deviance": poisson_deviance(y, pred["mean"]),
        "coverage_p10_p90": interval_coverage(y, pred["p10"], pred["p90"]),
    }
    if naive is not None:
        out["rel_mae_vs_naive"] = relative_mae(y, pred["mean"], naive)
    if insample_naive_mae is not None:
        out["mase"] = mase(y, pred["mean"], insample_naive_mae)
    joined = test[["district", "date", "bites"]].assign(mean=pred["mean"].to_numpy())
    out["peak_month_hit"] = peak_month_hit_rate(joined)
    return out
