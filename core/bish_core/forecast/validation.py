"""Honest validation (§13.5): rolling-origin time CV and spatial block CV.

Random K-fold on a time series leaks the future; neither function here ever
puts a test month before (or inside) the training window.
"""

from __future__ import annotations

from typing import Callable, Iterator

import numpy as np
import pandas as pd

from .metrics import evaluate_predictions, mae
from .models import SeasonalNaive

Split = tuple[str, np.ndarray, np.ndarray]  # (label, train_mask, test_mask)


def rolling_origin_splits(feats: pd.DataFrame, min_train_years: int = 3,
                          gap_months: int = 0) -> Iterator[Split]:
    """Train on years <= Y, test on year Y+1, slide forward.

    ``gap_months`` drops the last months of training (useful for horizon > 1).
    """
    known = feats["bites"].notna().to_numpy()
    years = sorted(feats.loc[known, "date"].dt.year.unique())
    for test_year in years[min_train_years:]:
        cutoff = pd.Timestamp(test_year, 1, 1) - pd.DateOffset(months=gap_months)
        train = (feats["date"] < cutoff).to_numpy() & known
        test = (feats["date"].dt.year == test_year).to_numpy() & known
        if train.any() and test.any():
            yield f"year={test_year}", train, test


def spatial_block_splits(feats: pd.DataFrame, group_col: str = "province",
                         test_from_year: int | None = None) -> Iterator[Split]:
    """Leave-one-province-out, also respecting time: train on other provinces in
    earlier years, test on the held-out province from ``test_from_year`` on.

    This shows whether the model generalises to districts it has never seen.
    """
    known = feats["bites"].notna().to_numpy()
    years = sorted(feats.loc[known, "date"].dt.year.unique())
    start = test_from_year or years[len(years) // 2]
    for g in sorted(feats[group_col].dropna().unique()):
        in_g = (feats[group_col] == g).to_numpy()
        train = ~in_g & (feats["date"].dt.year < start).to_numpy() & known
        test = in_g & (feats["date"].dt.year >= start).to_numpy() & known
        if train.any() and test.any():
            yield f"{group_col}={g}", train, test


def backtest(model_factory: Callable[[], object], feats: pd.DataFrame,
             splits: Iterator[Split]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit a fresh model per fold. Returns (per-fold metrics, out-of-fold predictions)."""
    rows, preds = [], []
    for label, tr_mask, te_mask in splits:
        train, test = feats[tr_mask], feats[te_mask]
        model = model_factory().fit(train)
        p = model.predict(test)
        naive = SeasonalNaive().fit(train).predict(test)["mean"]
        tr_naive = train.dropna(subset=["bites_lag12"])
        ins = mae(tr_naive["bites"], tr_naive["bites_lag12"]) if len(tr_naive) else None
        m = evaluate_predictions(test, p, naive=naive, insample_naive_mae=ins)
        m["fold"] = label
        m["model"] = getattr(model, "name", type(model).__name__)
        rows.append(m)
        preds.append(test[["district", "date", "bites"]].join(p).assign(fold=label))
    return pd.DataFrame(rows), (pd.concat(preds) if preds else pd.DataFrame())


def summarise(fold_metrics: pd.DataFrame) -> pd.Series:
    """Row-weighted mean across folds."""
    w = fold_metrics["n"]
    num = fold_metrics.select_dtypes("number").drop(columns=["n"])
    return (num.mul(w, axis=0).sum() / w.sum()).round(4)


def passes_gate(summary: pd.Series, max_rel_mae: float = 1.0) -> bool:
    """Deployment gate (§13.9): the model must beat seasonal naive."""
    return bool(summary.get("rel_mae_vs_naive", np.inf) < max_rel_mae)
