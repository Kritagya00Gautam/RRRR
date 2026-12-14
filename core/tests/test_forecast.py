import numpy as np
import pandas as pd
import pytest

from bish_core.forecast.demand import VialDemandParams, safety_stock, vial_demand
from bish_core.forecast.features import build_features, extend_panel, feature_columns
from bish_core.forecast.metrics import interval_coverage, poisson_deviance
from bish_core.forecast.models import PoissonGLM, SeasonalNaive, XGBForecaster
from bish_core.forecast.pipeline import drift_alert, run
from bish_core.forecast.validation import (backtest, passes_gate, rolling_origin_splits,
                                           spatial_block_splits, summarise)
from bish_core.simulator import simulate_panel


@pytest.fixture(scope="module")
def panel():
    return simulate_panel(n_districts=12, start_year=2016, end_year=2024, seed=3)


@pytest.fixture(scope="module")
def feats(panel):
    return build_features(panel)


def test_panel_is_labelled_simulated(panel):
    assert (panel["data_source"] == "simulated").all()
    assert panel["district"].str.startswith("SIM-").all()


@pytest.mark.parametrize("h", [1, 3])
def test_features_do_not_leak_future(panel, h):
    """Changing month t's (and later) data must not change features for month t."""
    base = build_features(panel, horizon=h)
    cut = pd.Timestamp("2020-07-01")
    tampered = panel.copy()
    future = tampered["date"] >= cut
    for c in ("bites", "rain_mm", "temp_mean_c", "ndvi"):
        tampered.loc[future, c] = tampered.loc[future, c] * 7 + 1000
    alt = build_features(tampered, horizon=h)
    cols = [c for c in feature_columns(base) if c not in ("paddy_transplant", "harvest")]
    for k in range(h):  # rows t .. t+h-1 may only use data up to t-1
        rows = base["date"] == cut + pd.DateOffset(months=k)
        pd.testing.assert_frame_equal(base.loc[rows, cols], alt.loc[rows, cols])


def test_rolling_origin_never_trains_on_test_period(feats):
    splits = list(rolling_origin_splits(feats, min_train_years=3))
    assert len(splits) == 6
    for _, tr, te in splits:
        assert feats.loc[tr, "date"].max() < feats.loc[te, "date"].min()


def test_spatial_blocks_hold_out_whole_province(feats):
    for _, tr, te in spatial_block_splits(feats):
        assert set(feats.loc[tr, "province"]).isdisjoint(feats.loc[te, "province"])
        assert feats.loc[tr, "date"].max() < feats.loc[te, "date"].min()


def test_xgboost_beats_baselines_with_calibrated_band(feats):
    res = {}
    for cls in (SeasonalNaive, PoissonGLM, XGBForecaster):
        fm, _ = backtest(cls, feats, rolling_origin_splits(feats, min_train_years=4))
        res[cls.__name__] = summarise(fm)
    x = res["XGBForecaster"]
    assert passes_gate(x)
    assert x["mae"] < res["SeasonalNaive"]["mae"]
    assert 0.65 <= x["coverage_p10_p90"] <= 0.95


def test_predictions_are_coherent(feats):
    train = feats[feats["date"] < "2023-01-01"]
    test = feats[feats["date"].dt.year == 2023]
    m = XGBForecaster().fit(train)
    p = m.predict(test)
    assert (p["p10"] <= p["p50"]).all() and (p["p50"] <= p["p90"]).all()
    assert (p["mean"] > 0).all()
    drivers = m.explain(test.head(2))
    assert len(drivers.iloc[0]["drivers"]) == 3


def test_pipeline_forecasts_future_months(panel):
    r = run(panel, months=2, min_train_years=4, vial_params=VialDemandParams(0.5, 8))
    fc = r.forecast
    assert set(fc["date"]) == {pd.Timestamp("2025-01-01"), pd.Timestamp("2025-02-01")}
    assert len(fc) == 2 * panel["district"].nunique()
    assert (fc["data_source"] == "modelled").all()
    assert np.allclose(fc["vials_mean"], fc["bites_mean"] * 4)
    assert {"seasonal_naive", "poisson_glm", "xgboost"} <= set(r.leaderboard.index)


def test_extend_panel_copies_calendar(panel):
    ext = extend_panel(panel, 7)
    row = ext[(ext["district"] == "SIM-D01") & (ext["date"] == "2025-07-01")].iloc[0]
    prev = panel[(panel["district"] == "SIM-D01") & (panel["date"] == "2024-07-01")].iloc[0]
    assert row["paddy_transplant"] == prev["paddy_transplant"] and np.isnan(row["bites"])


def test_vial_demand_does_not_double_discount():
    reported = VialDemandParams(0.5, 10, p_presents_to_facility=0.4, bites_basis="facility_reported")
    true = VialDemandParams(0.5, 10, p_presents_to_facility=0.4, bites_basis="estimated_true")
    assert vial_demand([100], reported)[0] == 500
    assert vial_demand([100], true)[0] == 200
    with pytest.raises(ValueError):
        VialDemandParams(1.5, 10)


def test_safety_stock_units():
    t = safety_stock(monthly_mean=60, monthly_sd=20, lead_time_days=28, service_level=0.95)
    # daily mean ~1.97, daily sd ~3.63 -> SS = 1.645*3.63*sqrt(28) ~ 31.6
    assert t.safety_stock == pytest.approx(31.6, abs=0.2)
    assert t.reorder_point == pytest.approx(1.971 * 28 + 31.6, abs=0.5)


def test_metrics():
    assert poisson_deviance([0, 2], [0.5, 2]) > 0
    assert poisson_deviance([3], [3]) == pytest.approx(0)
    assert interval_coverage([1, 5, 9], [0, 0, 0], [6, 6, 6]) == pytest.approx(2 / 3)


def test_drift_alert():
    y = pd.Series([10, 10, 10, 10, 10, 10])
    naive = pd.Series([12, 12, 12, 12, 12, 12])
    good = pd.Series([10, 10, 10, 10, 10, 10])
    bad = pd.Series([10, 10, 20, 20, 20, 20])
    m = pd.Series([1, 1, 2, 2, 3, 3])
    assert not drift_alert(y, good, naive, m)
    assert drift_alert(y, bad, naive, m)
