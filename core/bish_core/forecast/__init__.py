"""District x month snakebite forecasting (description.md §13)."""

from .features import build_features, extend_panel, feature_columns
from .models import PoissonGLM, SeasonalNaive, XGBForecaster
from .metrics import evaluate_predictions
from .validation import backtest, rolling_origin_splits, spatial_block_splits
from .demand import VialDemandParams, vial_demand, safety_stock

__all__ = [
    "build_features", "extend_panel", "feature_columns",
    "PoissonGLM", "SeasonalNaive", "XGBForecaster",
    "evaluate_predictions", "backtest", "rolling_origin_splits", "spatial_block_splits",
    "VialDemandParams", "vial_demand", "safety_stock",
]
