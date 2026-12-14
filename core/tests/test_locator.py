from datetime import timedelta

from bish_core.domain import DataSource, Freshness
from bish_core.ledger import EventType, StockEvent
from bish_core.locator import LocatorConfig, format_sms, locate
from bish_core.sms import sms_segments
from conftest import NOW

ORIGIN = (28.69, 80.62)  # next to KAI


def count(ledger, fid, qty, at, **kw):
    ledger.record(StockEvent(fid, EventType.COUNT, qty, at, product_code="PSV", **kw))


def times(mins):
    return lambda lat, lon, f: mins[f.id]


def test_skips_empty_clinic_and_ranks_by_road_time(ledger, facilities):
    count(ledger, "KAI", 0, NOW - timedelta(hours=1))
    count(ledger, "TIK", 18, NOW - timedelta(hours=1))
    count(ledger, "DAD", 30, NOW - timedelta(hours=2))
    res = locate(ledger, facilities.values(), *ORIGIN, NOW,
                 travel_time_fn=times({"KAI": 5, "TIK": 34, "DAD": 90, "FAR": 900}))
    assert [m.facility.id for m in res.verified] == ["TIK", "DAD"]
    assert res.nearest_any.facility.id == "KAI"   # still shown for stabilise & refer
    assert not res.warnings or "Road routing" not in res.warnings[0]


def test_stale_stock_is_unconfirmed_not_verified(ledger, facilities):
    count(ledger, "TIK", 18, NOW - timedelta(hours=100))
    res = locate(ledger, facilities.values(), *ORIGIN, NOW, travel_time_fn=times(
        {"KAI": 5, "TIK": 34, "DAD": 90, "FAR": 900}))
    assert not res.verified
    assert res.unconfirmed[0].facility.id == "TIK"
    assert res.unconfirmed[0].freshness is Freshness.STALE


def test_below_min_course_excluded(ledger, facilities):
    count(ledger, "TIK", 4, NOW)
    res = locate(ledger, facilities.values(), *ORIGIN, NOW, LocatorConfig(min_initial_course=10),
                 travel_time_fn=times({"KAI": 5, "TIK": 34, "DAD": 90, "FAR": 900}))
    assert not res.verified


def test_staleness_and_ventilator_penalties(ledger, facilities):
    count(ledger, "KAI", 20, NOW - timedelta(hours=60))  # recent but older
    count(ledger, "TIK", 20, NOW - timedelta(minutes=10))
    tt = times({"KAI": 30, "TIK": 33, "DAD": 900, "FAR": 900})
    res = locate(ledger, facilities.values(), *ORIGIN, NOW, travel_time_fn=tt)
    assert res.verified[0].facility.id == "TIK"          # 30*(1+0.5*60/72)=42.5 > 33
    res2 = locate(ledger, facilities.values(), *ORIGIN, NOW, travel_time_fn=tt, neurotoxic_hint=True)
    assert res2.verified[0].facility.has_ventilator


def test_routing_outage_falls_back_with_warning(ledger, facilities):
    count(ledger, "TIK", 20, NOW)

    def broken(*_):
        raise RuntimeError("osrm down")
    res = locate(ledger, facilities.values(), *ORIGIN, NOW, travel_time_fn=broken)
    assert res.verified and any("straight-line" in w for w in res.warnings)


def test_simulated_label_and_sms_length(ledger, facilities):
    count(ledger, "TIK", 20, NOW, data_source=DataSource.SIMULATED)
    res = locate(ledger, facilities.values(), *ORIGIN, NOW,
                 travel_time_fn=times({"KAI": 5, "TIK": 34, "DAD": 90, "FAR": 900}))
    msg = format_sms(res)
    assert "(SIM)" in msg and sms_segments(msg) == 1 and "No tourniquet" in msg
