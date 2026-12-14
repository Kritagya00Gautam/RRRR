from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from bish_core import atlas, trust
from bish_core.ledger import EventType, StockEvent
from conftest import NOW


def test_robust_z_flags_outlier():
    vals = [2, 3, 2, 4, 3, 2, 3, 80]
    assert trust.anomalies(vals) == [7]
    assert trust.anomalies([5, 5, 5, 5]) == []


def test_reporting_and_discrepancy_rates(ledger):
    for d in range(0, 10, 2):  # every other day
        ledger.record(StockEvent("KAI", EventType.COUNT, 10, NOW + timedelta(days=d), product_code="PSV"))
    ledger.record(StockEvent("KAI", EventType.COUNT, 7, NOW + timedelta(days=11), product_code="PSV"))
    assert trust.reporting_rate(ledger, "KAI", NOW, NOW + timedelta(days=10)) == pytest.approx(0.5)
    # the first count is an opening balance; only the last (10 -> 7) is a mismatch
    assert trust.discrepancy_rate(ledger, "KAI", NOW + timedelta(days=12)) == pytest.approx(1 / 6)
    r = trust.reliability(ledger, "KAI", NOW, NOW + timedelta(days=10), searches_shown=20, didnt_have_it=2)
    assert 0 < r.score < 1


def test_rates_and_cfr():
    df = pd.DataFrame({"bites": [100, 0], "deaths": [5, 0], "population": [200_000, 50_000]})
    out = atlas.rates(df)
    assert out.loc[0, "incidence_per_100k"] == 50
    assert out.loc[0, "cfr"] == 0.05
    assert np.isnan(out.loc[1, "cfr"])


def test_true_burden_is_a_range():
    lo, hi = atlas.true_burden_range([480], 5, 10)
    assert lo[0] == 2400 and hi[0] == 4800
    with pytest.raises(ValueError):
        atlas.true_burden_range([1], 0.5, 2)


def test_gi_star_finds_cluster():
    # 3x3 grid; high values clustered in one corner
    lats = np.repeat([27.0, 27.5, 28.0], 3)
    lons = np.tile([81.0, 81.5, 82.0], 3)
    vals = np.array([50, 48, 5, 47, 6, 4, 5, 4, 6], float)
    df = pd.DataFrame({"lat": lats, "lon": lons, "v": vals})
    out = atlas.hotspots(df, "v", band_km=60, alpha=0.1)
    assert out.loc[0, "gi_z"] > out.loc[8, "gi_z"]
    assert out.loc[0, "gi_z"] > 1.5


def test_coverage_gap_and_priority():
    assert atlas.coverage_gap([100, 100, 200], [60, 500, np.nan], 360) == 0.75
    df = pd.DataFrame({"vials_p90": [100, 10], "stock_coverage": [0.2, 2.0],
                       "cfr": [0.1, 0.01], "population": [5e5, 1e5]})
    p = atlas.priority_index(df)
    assert p.iloc[0] == 1.0 and p.iloc[1] == 0.0
