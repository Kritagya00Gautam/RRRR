from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from bish_api.config import Settings
from bish_api.forecast_service import compute
from bish_api.main import create_app
from bish_api.state import build_state

NOW = datetime(2026, 5, 10, 9, 0)
PW = "test-pass-123"


def settings(**kw):
    base = dict(demo=True, sim_districts=8, sim_start_year=2019, forecast_on_startup=False,
                forecast_months=2, secret="test-secret", demo_password=PW, data_dir=None,
                public_rate_per_min=1000)
    base.update(kw)
    return Settings(**base)


@pytest.fixture
def state():
    st = build_state(settings(), now=NOW)
    st.clock = lambda: NOW
    return st


@pytest.fixture
def client(state):
    with TestClient(create_app(state=state)) as c:
        yield c


def auth(client, email="officer@bish.demo"):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_health(client):
    r = client.get("/health")
    assert r.json()["ok"] and r.json()["demo"]


def test_login_signup_and_rbac(client):
    assert client.post("/api/v1/auth/login", json={"email": "officer@bish.demo", "password": "nope"}).status_code == 401
    assert client.get("/api/v1/facilities").status_code == 401
    r = client.post("/api/v1/auth/signup", json={"name": "A", "email": "a@x.org", "password": "longenough"})
    assert r.status_code == 201
    assert client.post("/api/v1/auth/signup", json={"name": "A", "email": "a@x.org", "password": "longenough"}).status_code == 409
    researcher = auth(client, "researcher@bish.demo")
    assert client.get("/api/v1/facilities", headers=researcher).status_code == 403
    assert client.get("/api/v1/auth/me", headers=researcher).json()["role"] == "researcher"


def test_unknown_login_and_self_signup_get_no_officer_powers(client):
    # A made-up email must not sign in, and a self-created account is read-only (viewer), never an officer.
    assert client.post("/api/v1/auth/login", json={"email": "random@gmail.com", "password": "whatever1"}).status_code == 401
    r = client.post("/api/v1/auth/signup", json={"name": "R", "email": "random@gmail.com", "password": "whatever1"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "viewer"
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/v1/facilities", headers=h).status_code == 200
    assert client.post("/api/v1/redistribution/plan", headers=h).status_code == 403


def test_tampered_token_rejected(client):
    h = auth(client)
    bad = {"Authorization": h["Authorization"][:-2] + "xx"}
    assert client.get("/api/v1/facilities", headers=bad).status_code == 401


def test_facilities_shape_matches_frontend(client):
    fs = client.get("/api/v1/facilities", headers=auth(client)).json()
    f = fs[0]
    for k in ("id", "name", "district", "province", "lat", "lon", "type", "coldChain", "ventilator", "minReserve",
              "lastVerifiedAt", "dataSource", "usable", "reserved", "quarantined", "status", "freshness", "batches"):
        assert k in f
    assert {x["dataSource"] for x in fs} == {"simulated"}
    assert sum(x["usable"] for x in fs) > 1000


def test_public_locator_no_auth(client, state):
    f = state.facilities[next(iter(state.facilities))]
    r = client.get("/api/v1/locator", params={"lat": f.lat, "lon": f.lon})
    assert r.status_code == 200
    body = r.json()
    assert set(body) >= {"verified", "unconfirmed", "nearestAny", "routingEstimated"}
    assert body["routingEstimated"] is True


def test_locator_rate_limited():
    st = build_state(settings(public_rate_per_min=2), now=NOW)
    st.clock = lambda: NOW
    with TestClient(create_app(state=st)) as c:
        codes = [c.get("/api/v1/locator", params={"lat": 28, "lon": 81}).status_code for _ in range(3)]
    assert codes[-1] == 429


def test_sms_webhook_updates_stock_and_is_idempotent(client, state):
    fid = next(f for f in state.facilities if f != "")
    phone = state.phone_for(fid)
    payload = {"from": phone, "text": "AV 33", "message_id": "gw-1"}
    r = client.post("/api/v1/sms/inbound", json=payload)
    assert "33 vials" in r.json()["reply"]
    assert "already recorded" in client.post("/api/v1/sms/inbound", json=payload).json()["reply"]
    stock = client.get(f"/api/v1/facilities/{fid}/stock", headers=auth(client)).json()
    assert sum(b["usable"] for b in stock["batches"] if b["product"] == "PSV") == 33
    # twilio-style form post
    r = client.post("/api/v1/sms/inbound", data={"From": phone, "Body": "STATUS", "MessageSid": "gw-2"})
    assert "usable" in r.json()["reply"]


def test_unknown_sender_does_not_change_stock(client, state):
    before = len(state.ledger.events())
    r = client.post("/api/v1/sms/inbound", json={"from": "+1-555", "text": "AV 999", "message_id": "x"})
    assert r.json()["action"] == "review"
    assert len(state.ledger.events()) == before


def test_need_sms_creates_transfer_proposals(client, state):
    h = auth(client)
    stockout = next(f for f in client.get("/api/v1/facilities", headers=h).json() if f["status"] == "stockout")
    reply = client.post("/api/v1/sms/simulate", headers=h, json={"facilityId": stockout["id"], "text": "NEED 10"}).json()
    assert "proposed" in reply
    ts = client.get("/api/v1/transfers", headers=h).json()
    assert ts and all(t["receiverId"] == stockout["id"] for t in ts)
    assert sum(t["qty"] for t in ts) <= 10


def test_transfer_lifecycle_and_reserve_guard(client, state):
    h = auth(client)
    assert client.post("/api/v1/redistribution/plan", headers=h).json() >= 1
    t = client.get("/api/v1/transfers", headers=h).json()[-1]
    donor_before = client.get(f"/api/v1/facilities/{t['donorId']}/stock", headers=h).json()["usable"]
    assert client.post(f"/api/v1/transfers/{t['id']}/approved", headers=h).json()["status"] == "approved"
    assert client.post(f"/api/v1/transfers/{t['id']}/dispatched", headers=h).json()["status"] == "dispatched"
    assert client.post(f"/api/v1/transfers/{t['id']}/received", headers=h).json()["status"] == "received"
    donor_after = client.get(f"/api/v1/facilities/{t['donorId']}/stock", headers=h).json()
    assert donor_after["usable"] == donor_before - t["qty"]
    assert donor_after["usable"] >= state.facilities[t["donorId"]].min_reserve_vials
    # illegal transition -> 409
    assert client.post(f"/api/v1/transfers/{t['id']}/approved", headers=h).status_code == 409
    # audit trail shows the batch's movement
    audit = client.get(f"/api/v1/audit/batch/{t['batchId']}", headers=h).json()
    assert {"transfer_out", "transfer_in"} <= {e["type"] for e in audit["events"]}


def test_incharge_scoped_to_own_facility(client, state):
    h = auth(client, "incharge@bish.demo")
    own = state.users["incharge@bish.demo"].facility_id
    other = next(f for f in state.facilities if f != own)
    ok = client.post("/api/v1/stock/events", headers=h, json={"facilityId": own, "type": "count", "qty": 5})
    assert ok.status_code == 201
    assert client.post("/api/v1/stock/events", headers=h,
                       json={"facilityId": other, "type": "count", "qty": 5}).status_code == 403


def test_stock_event_receive_and_undo(client, state):
    h = auth(client)
    fid = next(iter(state.facilities))
    r = client.post("/api/v1/stock/events", headers=h, json={
        "facilityId": fid, "type": "receive", "qty": 12, "lot": "T100", "expiry": "2027-09-30"})
    assert r.status_code == 201
    seq = r.json()["seq"]
    assert any(b["lot"] == "T100" for b in r.json()["facility"]["batches"])
    assert client.post(f"/api/v1/stock/events/{seq}/undo", headers=h).status_code == 200
    assert client.post(f"/api/v1/stock/events/{seq}/undo", headers=h).status_code == 409
    # receiving a lot without expiry is rejected
    assert client.post("/api/v1/stock/events", headers=h, json={
        "facilityId": fid, "type": "receive", "qty": 1, "lot": "T101"}).status_code == 422


def test_case_record_rejects_names_and_deducts_stock(client, state):
    h = auth(client)
    f = next(x for x in client.get("/api/v1/facilities", headers=h).json() if x["usable"] > 5)
    bad = client.post("/api/v1/cases", headers=h, json={"facilityId": f["id"], "patientName": "X", "doses": []})
    assert bad.status_code == 422
    r = client.post("/api/v1/cases", headers=h, json={
        "facilityId": f["id"], "syndrome": "neurotoxic", "severity": "red",
        "biteTime": "2026-05-10T06:00:00Z", "arrivalTime": "2026-05-10T07:30:00Z",
        "doses": [{"vials": 2}]})
    assert r.status_code == 201
    after = client.get(f"/api/v1/facilities/{f['id']}/stock", headers=h).json()["usable"]
    assert after == f["usable"] - 2
    assert state.cases[-1]["biteToArrivalMin"] == 90


def test_temperature_breach_quarantines_liquid(client, state):
    h = auth(client)
    fid = next(f.id for f in state.facilities.values()
               if any(state.catalog.batches[b].product_code == "PSL" and bal.usable
                      for b, bal in state.ledger.state(f.id, NOW).balances.items()))
    readings = [{"at": (NOW - timedelta(minutes=10 * i)).isoformat(), "tempC": 12.0} for i in range(6)]
    r = client.post("/api/v1/temperature", headers=h, json={"facilityId": fid, "readings": readings}).json()
    assert r["quarantined"] > 0 and r["breaches"]


def test_alerts_expiry_dataquality(client):
    h = auth(client)
    alerts = client.get("/api/v1/alerts", headers=h).json()
    assert any(a["type"] == "STOCKOUT" for a in alerts)
    assert alerts[0]["severity"] == "urgent"
    risks = client.get("/api/v1/expiry/risks", headers=h).json()
    assert risks and {"facility", "batch", "daysLeft", "surplus", "transferable", "status"} <= set(risks[0])
    dq = client.get("/api/v1/data-quality", headers=h).json()
    assert 0 <= dq["verifiedShare"] <= 1 and dq["rows"]


def test_pre_season_preview(client):
    r = client.get("/api/v1/redistribution/plan", headers=auth(client), params={"months": 4}).json()
    assert set(r) >= {"proposals", "shortfall", "needs"}


def test_atlas_public(client):
    r = client.get("/api/v1/atlas", params={"metric": "cfr"}).json()
    assert r["districts"] and {"hotspot", "giZ", "value"} <= set(r["districts"][0])


def test_forecast_503_then_ready(client, state):
    h = auth(client)
    assert client.get("/api/v1/forecast", headers=h).status_code == 503
    compute(state)
    r = client.get("/api/v1/forecast", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    d = body["districts"][0]
    assert any(s["p50"] is not None for s in d["series"]) and any(s["actual"] is not None for s in d["series"])
    assert body["leaderboard"] and body["demand"]["vialsPerCase"] == 10
    upd = client.post("/api/v1/forecast/demand-params", headers=h, json={"vialsPerCase": 8}).json()
    assert upd["vialsPerCase"] == 8


def test_serves_built_frontend_with_spa_fallback(tmp_path, monkeypatch, state):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<div id=root></div>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    monkeypatch.setenv("BISH_FRONTEND_DIST", str(tmp_path))
    with TestClient(create_app(state=state)) as c:
        assert c.get("/app/forecast").text == "<div id=root></div>"      # client-side route
        assert c.get("/assets/app.js").text == "console.log(1)"
        assert c.get("/api/v1/nope").status_code == 404                  # API 404s stay JSON
        assert c.get("/../backend/pyproject.toml").text == "<div id=root></div>"  # no path traversal
        assert c.get("/health").json()["ok"]


def test_snapshot_persistence_roundtrip(tmp_path):
    s = settings(data_dir=str(tmp_path))
    st = build_state(s, now=NOW)
    st.clock = lambda: NOW
    with TestClient(create_app(state=st)) as c:
        h = auth(c)
        fid = next(iter(st.facilities))
        c.post("/api/v1/stock/events", headers=h, json={"facilityId": fid, "type": "count", "qty": 77})
        c.post("/api/v1/redistribution/plan", headers=h)
    reloaded = build_state(s, now=NOW)
    assert reloaded.ledger.state(fid, NOW).usable(reloaded.catalog, "PSV") == 77
    assert len(reloaded.transfers.transfers) == len(st.transfers.transfers)
    assert reloaded.users.keys() == st.users.keys()


def test_frontend_assets_are_gzipped_and_cached(client):
    from pathlib import Path
    assets = Path(__file__).resolve().parents[2] / "frontend" / "dist" / "assets"
    js = sorted(assets.glob("*.js"), key=lambda p: p.stat().st_size) if assets.exists() else []
    if not js:
        pytest.skip("frontend not built")
    r = client.get(f"/assets/{js[-1].name}", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers.get("content-encoding") == "gzip"
    assert "immutable" in r.headers.get("cache-control", "")
    # index.html must NOT be cached forever, or users would never get a new version
    assert "immutable" not in client.get("/login").headers.get("cache-control", "")
