from datetime import timedelta

import pytest

from bish_core.ledger import EventType, StockEvent
from bish_core.sms_handler import Sender, SmsHandler
from conftest import NOW

PHONE = "+977-98000001"


@pytest.fixture
def handler(ledger, facilities):
    return SmsHandler(ledger, facilities, {PHONE: Sender("KAI", "rep1")},
                      gazetteer={"Tikapur": (28.53, 81.12)})


def test_av_records_and_confirms(handler, ledger, catalog):
    r = handler.handle(PHONE, "AV 12", NOW, "m1")
    assert "12 vials PSV recorded 09:00" in r.text and "UNDO" in r.text
    assert ledger.state("KAI", NOW).usable(catalog, "PSV") == 12


def test_gateway_retry_is_idempotent(handler, ledger):
    handler.handle(PHONE, "AV 12", NOW, "m1")
    r = handler.handle(PHONE, "AV 12", NOW, "m1")
    assert "already recorded" in r.text and len(ledger.events()) == 1


def test_unknown_sender_changes_nothing(handler, ledger):
    r = handler.handle("+977-1111", "AV 50", NOW, "m2")
    assert r.action == "review" and not ledger.events()


def test_implausible_needs_yes(handler, ledger, catalog):
    handler.handle(PHONE, "AV 12", NOW, "m1")
    r = handler.handle(PHONE, "AV 120", NOW + timedelta(minutes=1), "m2")
    assert "Reply YES" in r.text
    assert ledger.state("KAI", NOW + timedelta(minutes=2)).usable(catalog, "PSV") == 12
    handler.handle(PHONE, "YES", NOW + timedelta(minutes=2), "m3")
    assert ledger.state("KAI", NOW + timedelta(minutes=3)).usable(catalog, "PSV") == 120


def test_recv_used_status_undo(handler, ledger, catalog):
    handler.handle(PHONE, "RECV 40 B2311 EXP 0927", NOW, "a")
    assert "PSV:B2311" in catalog.batches
    r = handler.handle(PHONE, "USED 4", NOW + timedelta(minutes=1), "b")
    assert "36 left" in r.text
    assert "36 usable" in handler.handle(PHONE, "STATUS", NOW + timedelta(minutes=2)).text
    assert "undone use 4" in handler.handle(PHONE, "UNDO", NOW + timedelta(minutes=3)).text
    assert ledger.state("KAI", NOW + timedelta(minutes=4)).usable(catalog, "PSV") == 40


def test_temp_fail_and_need(handler, ledger, catalog):
    ledger.record(StockEvent("KAI", EventType.RECEIVE, 6, NOW, batch_id="PSL:L"))
    r = handler.handle(PHONE, "TEMP FAIL", NOW + timedelta(minutes=1), "t")
    assert r.action == "cold_chain_breach" and r.payload["quarantined"] == 6
    n = handler.handle(PHONE, "NEED 20", NOW, "n")
    assert n.action == "emergency_request" and n.payload["qty"] == 20


def test_public_snake(handler, ledger):
    ledger.record(StockEvent("TIK", EventType.COUNT, 18, NOW, product_code="PSV"))
    r = handler.handle("+977-public", "SNAKE Tikapur", NOW + timedelta(minutes=1))
    assert "Tikapur Hosp" in r.text and len(r.text) <= 160
    bad = handler.handle("+977-public", "SNAKE Nowhere", NOW)
    assert bad.action == "locate_failed" and "102" in bad.text


def test_garbage_gets_help(handler):
    r = handler.handle(PHONE, "hello there", NOW)
    assert r.action == "review" and "HELP" in r.text
