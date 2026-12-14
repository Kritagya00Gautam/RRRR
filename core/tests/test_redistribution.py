from datetime import timedelta

import pytest

from bish_core import expiry, redistribution
from bish_core.ledger import EventType, StockEvent
from bish_core.redistribution import SeasonNeed, pre_season_plan
from bish_core.transfers import Status, TransferService, TransitionError
from conftest import NOW


def rt(mins):
    return lambda a, b: mins.get((a.id, b.id), mins.get((b.id, a.id), 999))


ROADS = rt({("KAI", "TIK"): 40, ("KAI", "DAD"): 120, ("TIK", "DAD"): 150, ("KAI", "FAR"): 900,
            ("TIK", "FAR"): 900, ("DAD", "FAR"): 900})


def recv(ledger, fid, qty, batch, at=NOW):
    ledger.record(StockEvent(fid, EventType.RECEIVE, qty, at, batch_id=batch))


def test_emergency_respects_reserve_and_prefers_nearest(ledger, facilities):
    recv(ledger, "TIK", 12, "PSV:B")
    recv(ledger, "DAD", 30, "PSV:B")
    plan = redistribution.emergency(ledger, facilities.values(), "KAI", 20, "PSV", NOW, ROADS, seed=1)
    by = {p.donor_id: p.qty for p in plan.proposals}
    assert by["TIK"] == 7                      # 12 - reserve 5
    assert by["DAD"] == 13
    assert plan.proposals[0].donor_id == "TIK"
    assert not plan.shortfall


def test_emergency_sends_near_expiry_first(ledger, facilities):
    recv(ledger, "TIK", 10, "PSV:B")
    recv(ledger, "TIK", 10, "PSV:A")
    plan = redistribution.emergency(ledger, facilities.values(), "KAI", 5, "PSV", NOW, ROADS)
    assert plan.proposals[0].batch_id == "PSV:A"


def test_emergency_no_liquid_to_facility_without_cold_chain(ledger, facilities):
    recv(ledger, "TIK", 30, "PSL:L")
    plan = redistribution.emergency(ledger, facilities.values(), "DAD", 5, "PSV", NOW, ROADS)
    assert not plan.proposals and plan.shortfall == {"DAD": 5}


def test_emergency_ignores_stale_donor(ledger, facilities):
    recv(ledger, "TIK", 30, "PSV:B", at=NOW - timedelta(hours=100))
    plan = redistribution.emergency(ledger, facilities.values(), "KAI", 5, "PSV", NOW, ROADS)
    assert not plan.proposals


def test_expiry_prevention_moves_surplus_to_need(ledger, facilities):
    recv(ledger, "DAD", 40, "PSV:A")  # low demand, expiring
    recv(ledger, "KAI", 2, "PSV:B")
    now = NOW + timedelta(minutes=1)
    risks = expiry.scan(ledger, facilities.values(), now, lambda f, p, a, b: 0.0)
    demand = lambda f, p, a, b: {"KAI": 0.3}.get(f, 0.0) * (b - a).days
    plan = redistribution.expiry_prevention(ledger, facilities.values(), risks, now, demand, ROADS)
    assert plan.proposals and plan.proposals[0].receiver_id == "KAI"
    moved = sum(p.qty for p in plan.proposals if p.donor_id == "DAD")
    assert moved <= 40 - facilities["DAD"].min_reserve_vials


def test_pre_season_milp(facilities, catalog):
    psv = catalog.products["PSV"]
    needs = [SeasonNeed("KAI", 5, 40), SeasonNeed("TIK", 20, 10), SeasonNeed("DAD", 60, 5)]
    plan = pre_season_plan(facilities.values(), needs, psv, ROADS)
    # KAI needs 40+5-5 = 40; TIK surplus 20-15=5; DAD surplus 60-10=50
    assert sum(p.qty for p in plan.proposals if p.receiver_id == "KAI") == 40
    assert any(p.donor_id == "TIK" and p.qty == 5 for p in plan.proposals)  # nearest used fully first
    assert not plan.shortfall


def test_pre_season_shortfall_when_no_supply(facilities, catalog):
    plan = pre_season_plan(facilities.values(), [SeasonNeed("KAI", 0, 30), SeasonNeed("TIK", 5, 0)],
                           catalog.products["PSV"], ROADS)
    assert plan.shortfall["KAI"] == 35


def test_transfer_lifecycle_moves_stock(ledger, facilities, catalog):
    recv(ledger, "TIK", 20, "PSV:B")
    svc = TransferService(ledger, facilities)
    p = redistribution.emergency(ledger, facilities.values(), "KAI", 10, "PSV", NOW, ROADS).proposals[0]
    t = svc.propose(p, NOW)
    svc.approve(t.id, NOW + timedelta(minutes=1), "officer")
    st = ledger.state("TIK", NOW + timedelta(minutes=2))
    assert st.reserved(catalog, "PSV") == 10 and st.usable(catalog, "PSV") == 10
    svc.dispatch(t.id, NOW + timedelta(minutes=10), "tik")
    svc.receive(t.id, NOW + timedelta(hours=1), "kai")
    assert ledger.state("TIK", NOW + timedelta(hours=2)).usable(catalog, "PSV") == 10
    assert ledger.state("KAI", NOW + timedelta(hours=2)).usable(catalog, "PSV") == 10
    assert t.status is Status.RECEIVED
    with pytest.raises(TransitionError):
        svc.dispatch(t.id, NOW + timedelta(hours=3), "x")


def test_reservation_expires(ledger, facilities, catalog):
    recv(ledger, "TIK", 20, "PSV:B")
    svc = TransferService(ledger, facilities)
    p = redistribution.emergency(ledger, facilities.values(), "KAI", 10, "PSV", NOW, ROADS).proposals[0]
    t = svc.propose(p, NOW)
    svc.approve(t.id, NOW, "officer")
    assert svc.expire_reservations(NOW + timedelta(minutes=61)) == [t]
    assert ledger.state("TIK", NOW + timedelta(minutes=62)).usable(catalog, "PSV") == 20


def test_approve_refuses_to_breach_reserve(ledger, facilities):
    recv(ledger, "TIK", 8, "PSV:B")
    svc = TransferService(ledger, facilities)
    t = svc.propose(redistribution.TransferProposal("TIK", "KAI", "PSV", 6, 40, "manual", "PSV:B"), NOW)
    with pytest.raises(TransitionError):
        svc.approve(t.id, NOW, "officer")
