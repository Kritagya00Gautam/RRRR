from datetime import timedelta

from bish_core import coldchain, expiry
from bish_core.coldchain import Reading
from bish_core.domain import Formulation
from bish_core.ledger import EventType, StockEvent
from conftest import NOW


def per_day(rate):
    return lambda fid, prod, start, end: rate * (end - start).days


def test_fefo_surplus_and_reserve(ledger, facilities):
    # batch A expires 2026-08-31 (77 days), batch B long dated
    ledger.record(StockEvent("KAI", EventType.RECEIVE, 30, NOW, batch_id="PSV:A"))
    ledger.record(StockEvent("KAI", EventType.RECEIVE, 3, NOW, batch_id="PSV:B"))
    risks = expiry.scan(ledger, [facilities["KAI"]], NOW + timedelta(minutes=1), per_day(0.1))
    a = next(r for r in risks if r.batch_id == "PSV:A")
    assert a.status == "threshold" and a.threshold == 90
    assert round(a.expected_use) == 8           # ~0.1/day x 77 days
    assert a.surplus_at_risk == 22
    # 33 usable - 5 reserve = 28 transferable max; surplus 22 fits
    assert a.transferable == 22


def test_threshold_alerts_once_and_survive_skipped_days(ledger, facilities):
    ledger.record(StockEvent("KAI", EventType.RECEIVE, 30, NOW, batch_id="PSV:A"))
    seen = set()
    first = expiry.scan(ledger, [facilities["KAI"]], NOW + timedelta(minutes=1), per_day(0), seen)
    again = expiry.scan(ledger, [facilities["KAI"]], NOW + timedelta(days=1), per_day(0), seen)
    assert first and not again
    # job skipped from day 77 to day 55: the 60-day threshold still fires
    later = expiry.scan(ledger, [facilities["KAI"]], NOW + timedelta(days=22), per_day(0), seen)
    assert [r.threshold for r in later] == [60]


def test_expired_flagged_for_regulator(ledger, facilities):
    ledger.record(StockEvent("KAI", EventType.RECEIVE, 4, NOW - timedelta(days=60), batch_id="PSV:X"))
    risks = expiry.scan(ledger, [facilities["KAI"]], NOW, per_day(0))
    assert any(r.status == "expired" and r.usable == 4 and r.transferable == 0 for r in risks)


def test_value_at_risk(ledger, facilities):
    ledger.record(StockEvent("KAI", EventType.RECEIVE, 10, NOW, batch_id="PSV:A"))
    risks = expiry.scan(ledger, [facilities["KAI"]], NOW + timedelta(minutes=1), per_day(0))
    assert expiry.value_at_risk(risks, {"PSV": 1000}) == 10_000


def test_temp_fail_quarantines_liquid(ledger, catalog):
    ledger.record(StockEvent("KAI", EventType.RECEIVE, 6, NOW, batch_id="PSL:L"))
    ledger.record(StockEvent("KAI", EventType.RECEIVE, 4, NOW, batch_id="PSV:B"))
    evs = coldchain.handle_temp_report(ledger, "KAI", ok=False, now=NOW + timedelta(hours=1))
    assert sum(e.qty for e in evs) == 6
    st = ledger.state("KAI", NOW + timedelta(hours=2))
    assert st.usable(catalog, "PSL") == 0 and st.usable(catalog, "PSV") == 4


def test_logger_breach_detection():
    t0 = NOW
    readings = [Reading(t0 + timedelta(minutes=10 * i), v) for i, v in enumerate([5, 5, 9.5, 5, 5])]
    assert coldchain.find_breaches(readings, Formulation.LIQUID) == []  # short spike tolerated
    long = [Reading(t0 + timedelta(minutes=10 * i), 11) for i in range(5)]
    assert len(coldchain.find_breaches(long, Formulation.LIQUID)) == 1
    frozen = [Reading(t0, -1.0)]
    b = coldchain.find_breaches(frozen, Formulation.LIQUID)
    assert b and b[0].frozen                                               # freezing always counts
    assert coldchain.find_breaches(long, Formulation.LYOPHILISED) == []  # 11 C is fine for lyophilised
