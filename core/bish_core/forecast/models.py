"""Forecast models (§13.4).

All models share one interface::

    model.fit(train_feats)                -> self
    model.predict(feats) -> DataFrame[mean, p10, p50, p90]

``feats`` comes from :func:`build_features` and must contain ``bites`` (for
fitting) and ``population``.

* :class:`SeasonalNaive` – same month last year. Baseline 1: must be beaten.
* :class:`PoissonGLM`    – Poisson regression on the rate with population
  weights (equivalent to a ``log(population)`` offset). Baseline 2.
* :class:`XGBForecaster` – XGBoost ``count:poisson`` with
  ``base_margin = log(population)`` for the mean, plus an XGBoost
  multi-quantile model on the *rate per 100k* for P10/P50/P90.

Fix relative to the draft: the draft fitted quantiles on raw counts without
the population offset, so P50 and the Poisson mean lived on different scales.
Here both models use population, quantiles are made non-crossing, and the
band is widened by Poisson count noise so small districts are not
over-confident.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import xgboost as xgb
from scipy.stats import poisson
from sklearn.impute import SimpleImputer
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import feature_columns

QUANTILES = (0.1, 0.5, 0.9)


def _poisson_band(mean: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu = np.clip(mean, 1e-9, None)
    return poisson.ppf(0.1, mu), poisson.ppf(0.5, mu), poisson.ppf(0.9, mu)


def _frame(mean, p10, p50, p90, index) -> pd.DataFrame:
    q = np.sort(np.vstack([p10, p50, p90]).T, axis=1)  # enforce non-crossing
    return pd.DataFrame({"mean": mean, "p10": q[:, 0], "p50": q[:, 1], "p90": q[:, 2]}, index=index)


class SeasonalNaive:
    name = "seasonal_naive"

    def fit(self, train: pd.DataFrame) -> "SeasonalNaive":
        tr = train.dropna(subset=["bites"])
        self._fallback = (tr.groupby(["district", tr["date"].dt.month])["bites"].mean())
        self._global = float(tr["bites"].mean())
        return self

    def predict(self, feats: pd.DataFrame) -> pd.DataFrame:
        pred = feats["bites_lag12"].copy()
        miss = pred.isna()
        if miss.any():
            keys = list(zip(feats.loc[miss, "district"], feats.loc[miss, "date"].dt.month))
            pred[miss] = [self._fallback.get(k, self._global) for k in keys]
        mean = pred.fillna(self._global).to_numpy(float)
        return _frame(mean, *_poisson_band(mean), index=feats.index)


class PoissonGLM:
    name = "poisson_glm"

    def __init__(self, alpha: float = 1e-3):
        self.alpha = alpha

    def fit(self, train: pd.DataFrame) -> "PoissonGLM":
        tr = train.dropna(subset=["bites"])
        self.cols = [c for c in feature_columns(tr) if c not in ("log_pop",) and tr[c].notna().any()]
        self.model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                   PoissonRegressor(alpha=self.alpha, max_iter=1000))
        pop = tr["population"].to_numpy(float)
        self.model.fit(tr[self.cols], tr["bites"].to_numpy(float) / pop,
                       poissonregressor__sample_weight=pop)
        return self

    def predict(self, feats: pd.DataFrame) -> pd.DataFrame:
        mean = self.model.predict(feats[self.cols]) * feats["population"].to_numpy(float)
        return _frame(mean, *_poisson_band(mean), index=feats.index)


@dataclass
class XGBForecaster:
    name: str = "xgboost"
    num_boost_round: int = 600
    early_stopping_rounds: int = 50
    valid_frac: float = 0.15
    point_params: dict = field(default_factory=lambda: dict(
        objective="count:poisson", eta=0.05, max_depth=4, min_child_weight=5,
        subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, max_delta_step=0.7,
        eval_metric="poisson-nloglik", tree_method="hist", seed=7))
    quantile_params: dict = field(default_factory=lambda: dict(
        objective="reg:quantileerror", quantile_alpha=np.array(QUANTILES),
        eta=0.05, max_depth=4, min_child_weight=5, subsample=0.8, tree_method="hist", seed=7))
    widen_with_poisson: bool = True
    calibrate: bool = True
    target_miss: float = 0.2   # P10–P90 nominally misses 20 %

    def _split(self, tr: pd.DataFrame):
        # time-ordered validation tail for early stopping (never random)
        cut = tr["date"].quantile(1 - self.valid_frac)
        return tr[tr["date"] <= cut], tr[tr["date"] > cut]

    def fit(self, train: pd.DataFrame) -> "XGBForecaster":
        tr = train.dropna(subset=["bites"]).sort_values("date")
        self.cols = [c for c in feature_columns(tr) if tr[c].notna().any()]
        fit_part, val_part = self._split(tr)
        if len(val_part) == 0:
            fit_part, val_part = tr, tr

        def dm(d, rate=False):
            y = d["bites"].to_numpy(float)
            if rate:
                return xgb.DMatrix(d[self.cols], label=y / d["population"].to_numpy(float) * 1e5)
            return xgb.DMatrix(d[self.cols], label=y, base_margin=np.log(d["population"].to_numpy(float)))

        dtr, dval = dm(fit_part), dm(val_part)
        b = xgb.train(self.point_params, dtr, self.num_boost_round, evals=[(dval, "val")],
                      early_stopping_rounds=self.early_stopping_rounds, verbose_eval=False)
        self.best_rounds = b.best_iteration + 1

        # Conformalised quantile regression (CQR) in log1p space: fit on the early
        # part, measure how far the held-out tail falls outside the band, and
        # widen by that amount so P10–P90 really covers ~80 %.
        self.point, self.quant, self.cqr_margin = b, xgb.train(
            self.quantile_params, dm(fit_part, rate=True), self.best_rounds), 0.0
        if self.calibrate and val_part is not fit_part and len(val_part) >= 20:
            raw = self._raw_band(val_part)
            y = np.log1p(val_part["bites"].to_numpy(float))
            e = np.maximum(np.log1p(raw[0]) - y, y - np.log1p(raw[1]))
            n = len(e)
            level = min(1.0, (1 - self.target_miss) * (1 + 1 / n))
            self.cqr_margin = float(max(0.0, np.quantile(e, level)))

        # refit on all training data with the chosen number of rounds
        self.point = xgb.train(self.point_params, dm(tr), self.best_rounds)
        self.quant = xgb.train(self.quantile_params, dm(tr, rate=True), self.best_rounds)
        return self

    def _raw_band(self, feats: pd.DataFrame):
        pop = feats["population"].to_numpy(float)
        mean = self.point.predict(xgb.DMatrix(feats[self.cols], base_margin=np.log(pop)))
        q = self.quant.predict(xgb.DMatrix(feats[self.cols]))
        q = np.sort(np.clip(q, 0, None) * pop[:, None] / 1e5, axis=1)
        p10, p50, p90 = q[:, 0], q[:, 1], q[:, 2]
        if self.widen_with_poisson:
            lo, _, hi = _poisson_band(mean)
            p10, p90 = np.minimum(p10, lo), np.maximum(p90, hi)
        return p10, p90, p50, mean

    def predict(self, feats: pd.DataFrame) -> pd.DataFrame:
        p10, p90, p50, mean = self._raw_band(feats)
        if self.cqr_margin:
            p10 = np.clip(np.expm1(np.log1p(p10) - self.cqr_margin), 0, None)
            p90 = np.expm1(np.log1p(p90) + self.cqr_margin)
        return _frame(mean, p10, p50, p90, index=feats.index)

    def explain(self, feats: pd.DataFrame, top: int = 3) -> pd.DataFrame:
        """Per-row SHAP drivers from XGBoost's built-in TreeSHAP (no ``shap`` package needed).

        For a Poisson model SHAP values are additive in log space, so each
        driver is reported as a multiplicative effect: exp(phi) - 1.
        """
        pop = feats["population"].to_numpy(float)
        contrib = self.point.predict(xgb.DMatrix(feats[self.cols], base_margin=np.log(pop)),
                                     pred_contribs=True)[:, :-1]  # drop bias column
        rows = []
        for i, idx in enumerate(feats.index):
            order = np.argsort(-np.abs(contrib[i]))[:top]
            rows.append({
                "index": idx,
                "drivers": [(self.cols[j], round(float(np.expm1(contrib[i, j])) * 100, 1)) for j in order],
            })
        return pd.DataFrame(rows).set_index("index")

    def shap_values(self, feats: pd.DataFrame) -> pd.DataFrame:
        pop = feats["population"].to_numpy(float)
        c = self.point.predict(xgb.DMatrix(feats[self.cols], base_margin=np.log(pop)), pred_contribs=True)
        return pd.DataFrame(c[:, :-1], columns=self.cols, index=feats.index)
