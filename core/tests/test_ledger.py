from datetime import timedelta

import pytest

from bish_core.domain import Formulation
from bish_core.ledger import EventType, StockEvent
from conftest import NOW


def ev(t, qty, at, **kw):
    kw.setdefault("reported_by", "u1")
    return StockEvent("KAI", t, qty, at, **kw)


def test_receive_use_fefo(ledger, catalog):
    ledger.record(ev(EventType.RECEIVE, 10, NOW, batch_id="PSV:B"))
    ledger.record(ev(EventType.RECEIVE, 5, NOW, batch_id="PSV:A"))
    ledger.record(ev(EventType.USE, 7, NOW + timedelta(hours=1), product_code="PSV"))
    st = ledger.state("KAI", NOW + timedelta(hours=2))
    # earliest-expiring batch A is used first
    assert st.balances["PSV:A"].usable == 0
    assert st.balances["PSV:B"].usable == 8
    assert st.usable(catalog, "PSV") == 8


def test_count_is_absolute_not_summed(ledger, catalog):
    ledger.record(ev(EventType.COUNT, 12, NOW, product_code="PSV"))
    ledger.record(ev(EventType.COUNT, 12, NOW + timedelta(hours=1), product_code="PSV"))
    st = ledger.state("KAI", NOW + timedelta(hours=2))
    assert st.usable(catalog, "PSV") == 12          # not 24
    assert st.balances["PSV:UNBATCHED"].usable == 12


def test_count_reconciles_and_logs_discrepancy(ledger, catalog):
    ledger.record(ev(EventType.RECEIVE, 20, NOW, batch_id="PSV:B"))
    ledger.record(ev(EventType.USE, 3, NOW + timedelta(hours=1), product_code="PSV"))
    ledger.record(ev(EventType.COUNT, 15, NOW + timedelta(hours=2), product_code="PSV"))
    st = ledger.state("KAI", NOW + timedelta(hours=3))
    assert st.usable(catalog, "PSV") == 15
    d = st.discrepancies[-1]
    assert (d.expected, d.reported, d.diff, d.kind) == (17, 15, -2, "count_mismatch")


def test_use_does_not_refresh_verification(ledger):
    ledger.record(ev(EventType.COUNT, 12, NOW, product_code="PSV"))
    ledger.record(ev(EventType.USE, 2, NOW + timedelta(hours=50), product_code="PSV"))
    st = ledger.state("KAI", NOW + timedelta(hours=51))
    assert st.last_verified_at == NOW
    assert st.last_event_at == NOW + timedelta(hours=50)


def test_out_of_order_sms_replayed_by_occurred_at(ledger, catalog):
    ledger.record(ev(EventType.USE, 2, NOW + timedelta(hours=2), product_code="PSV"))
    ledger.record(ev(EventType.COUNT, 10, NOW, product_code="PSV"))  # arrives late
    st = ledger.state("KAI", NOW + timedelta(hours=3))
    assert st.usable(catalog, "PSV") == 8
    assert not st.discrepancies


def test_idempotency(ledger, catalog):
    a, created_a = ledger.record(ev(EventType.COUNT, 10, NOW, product_code="PSV", idempotency_key="m1"))
    b, created_b = ledger.record(ev(EventType.COUNT, 10, NOW, product_code="PSV", idempotency_key="m1"))
    assert created_a and not created_b and a.seq == b.seq
    assert len(ledger.events()) == 1


def test_undo_within_window(ledger, catalog):
    ledger.record(ev(EventType.COUNT, 10, NOW, product_code="PSV"))
    ledger.record(ev(EventType.COUNT, 120, NOW + timedelta(minutes=1), product_code="PSV"))
    assert ledger.undo_last("KAI", "u1", NOW + timedelta(minutes=5)) is not None
    assert ledger.state("KAI", NOW + timedelta(minutes=6)).usable(catalog, "PSV") == 10


def test_undo_outside_window_or_other_reporter(ledger):
    ledger.record(ev(EventType.COUNT, 10, NOW, product_code="PSV"))
    assert ledger.undo_last("KAI", "u1", NOW + timedelta(minutes=31)) is None
    assert ledger.undo_last("KAI", "someone-else", NOW + timedelta(minutes=1)) is None


def test_expired_never_usable(ledger, catalog):
    ledger.record(ev(EventType.RECEIVE, 7, NOW - timedelta(days=30), batch_id="PSV:X"))
    st = ledger.state("KAI", NOW)
    assert st.usable(catalog, "PSV") == 0
    assert st.expired(catalog, "PSV") == 7


def test_overuse_logs_insufficient_stock(ledger, catalog):
    ledger.record(ev(EventType.RECEIVE, 2, NOW, batch_id="PSV:B"))
    ledger.record(ev(EventType.USE, 5, NOW + timedelta(hours=1), product_code="PSV"))
    st = ledger.state("KAI", NOW + timedelta(hours=2))
    assert st.usable(catalog) == 0
    assert st.discrepancies[-1].kind == "insufficient_stock"


def test_quarantine_liquid_only(ledger, catalog):
    ledger.record(ev(EventType.RECEIVE, 6, NOW, batch_id="PSL:L"))
    ledger.record(ev(EventType.RECEIVE, 4, NOW, batch_id="PSV:B"))
    ledger.quarantine_formulation("KAI", Formulation.LIQUID, NOW + timedelta(hours=1), "test")
    st = ledger.state("KAI", NOW + timedelta(hours=2))
    assert st.usable(catalog, "PSL") == 0 and st.quarantined(catalog, "PSL") == 6
    assert st.usable(catalog, "PSV") == 4


def test_validation(ledger):
    with pytest.raises(ValueError):
        StockEvent("KAI", EventType.USE, -1, NOW, product_code="PSV")
    with pytest.raises(KeyError):
        ledger.record(ev(EventType.RECEIVE, 1, NOW, batch_id="nope"))
