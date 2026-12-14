"""End-to-end forecast run (§13.9).

1. Back-test baselines and XGBoost with rolling-origin CV.
2. Gate: XGBoost must beat seasonal naive, otherwise fall back to the best baseline.
3. Forecast the next ``months`` months with a *direct* strategy (one model per
   horizon h, each using only features lagged >= h).
4. Attach SHAP drivers, vial demand and a ``data_source='modelled'`` label.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .demand import VialDemandParams, vial_demand
from .features import build_features, extend_panel
from .metrics import mae
from .models import PoissonGLM, SeasonalNaive, XGBForecaster
from .validation import backtest, passes_gate, rolling_origin_splits, summarise

MODELS = {
    "seasonal_naive": SeasonalNaive,
    "poisson_glm": PoissonGLM,
    "xgboost": XGBForecaster,
}


@dataclass
class ForecastRun:
    leaderboard: pd.DataFrame
    chosen_model: str
    gate_passed: bool
    forecast: pd.DataFrame
    fold_metrics: pd.DataFrame
    notes: list[str] = field(default_factory=list)


def run(panel: pd.DataFrame, months: int = 3, min_train_years: int = 3,
        vial_params: VialDemandParams | None = None, model_version: str = "dev",
        explain: bool = True) -> ForecastRun:
    feats1 = build_features(panel, horizon=1)

    folds, rows = [], []
    for name, cls in MODELS.items():
        fm, _ = backtest(cls, feats1, rolling_origin_splits(feats1, min_train_years))
        folds.append(fm)
        s = summarise(fm)
        s["model"] = name
        rows.append(s)
    leaderboard = pd.DataFrame(rows).set_index("model").sort_values("mae")
    fold_metrics = pd.concat(folds, ignore_index=True)

    gate = passes_gate(leaderboard.loc["xgboost"])
    notes = []
    if gate:
        chosen = "xgboost"
    else:
        chosen = leaderboard.index[0]
        notes.append(f"XGBoost did not beat seasonal naive; using {chosen}. Previous model should be kept.")

    ext = extend_panel(panel, months)
    last_known = pd.to_datetime(panel["date"]).max().to_period("M").to_timestamp()
    out = []
    for h in range(1, months + 1):
        f = build_features(ext, horizon=h)
        train = f[f["bites"].notna()]
        target_date = last_known + pd.DateOffset(months=h)
        rows_h = f[f["date"] == target_date]
        model = MODELS[chosen]().fit(train)
        pred = model.predict(rows_h)
        res = rows_h[["district", "date", "population"]].join(pred)
        res["horizon"] = h
        if explain and isinstance(model, XGBForecaster):
            res = res.join(model.explain(rows_h))
        out.append(res)

    fc = pd.concat(out).rename(columns={"mean": "bites_mean", "p10": "bites_p10",
                                        "p50": "bites_p50", "p90": "bites_p90"})
    if vial_params is not None:
        for q in ("mean", "p10", "p50", "p90"):
            fc[f"vials_{q}"] = vial_demand(fc[f"bites_{q}"], vial_params)
    fc["model"] = chosen
    fc["model_version"] = model_version
    fc["data_source"] = "modelled"
    return ForecastRun(leaderboard, chosen, gate, fc.reset_index(drop=True), fold_metrics, notes)


def drift_alert(actual: pd.Series, forecast: pd.Series, naive: pd.Series, by_month: pd.Series,
                threshold: float = 1.2, consecutive: int = 2) -> bool:
    """Alert when the model's monthly MAE / naive MAE exceeds ``threshold`` for
    ``consecutive`` months in a row (§13.9 drift monitoring)."""
    df = pd.DataFrame({"y": actual, "f": forecast, "n": naive, "m": by_month})
    ratios = []
    for _, g in df.groupby("m", sort=True):
        base = mae(g["y"], g["n"])
        ratios.append(mae(g["y"], g["f"]) / base if base > 0 else np.nan)
    run_len = 0
    for r in ratios:
        run_len = run_len + 1 if (r == r and r > threshold) else 0
        if run_len >= consecutive:
            return True
    return False
