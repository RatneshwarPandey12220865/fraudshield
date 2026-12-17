import uuid
from datetime import datetime, timedelta, timezone

from tests.conftest import API, INGEST, register

T0 = datetime(2026, 3, 1, 21, 0, tzinfo=timezone.utc)  # 02:30 IST - night-time


def normal(account="ACC1", amount="850.00", minutes=0, **kw):
    return {"external_id": f"T-{uuid.uuid4().hex}", "account_id": account, "amount": amount,
            "txn_type": "pos", "merchant_category": "grocery", "channel": "pos_terminal", "device_id": "D-1",
            "account_age_days": 900, "occurred_at": (T0 - timedelta(days=5, minutes=-minutes)).isoformat(), **kw}


def takeover(account="ACC1", k=0):
    return {"external_id": f"F-{uuid.uuid4().hex}", "account_id": account, "amount": "45000.00",
            "txn_type": "online_payment", "merchant_category": "crypto", "channel": "web", "device_id": "EVIL",
            "is_international": True, "account_age_days": 900,
            "occurred_at": (T0 + timedelta(minutes=4 * k)).isoformat()}


def seed_history(client, account="ACC1", n=12):
    for i in range(n):
        assert client.post(f"{API}/transactions", headers=INGEST, json=normal(account, minutes=i * 600)).status_code == 201


def test_first_user_is_admin_and_later_users_are_viewers(client):
    admin = register(client, "admin@bank.example.com")
    viewer = register(client, "viewer@bank.example.com")
    assert client.get(f"{API}/auth/me", headers=admin).json()["role"] == "admin"
    assert client.get(f"{API}/auth/me", headers=viewer).json()["role"] == "viewer"
    # viewers cannot submit transactions or edit cases
    assert client.post(f"{API}/transactions", headers=viewer, json=normal()).status_code == 403
    assert client.post(f"{API}/transactions", json=normal()).status_code == 401
    assert client.post(f"{API}/transactions", headers={"X-API-Key": "wrong"}, json=normal()).status_code == 401


def test_ingestion_is_idempotent(client, admin):
    body = normal()
    first = client.post(f"{API}/transactions", headers=INGEST, json=body)
    assert first.status_code == 201
    again = client.post(f"{API}/transactions", headers=INGEST, json=body)
    assert again.status_code == 200 and again.json()["duplicate"] is True
    assert again.json()["transaction"]["id"] == first.json()["transaction"]["id"]
    assert client.get(f"{API}/transactions", headers=admin).json()["total"] == 1


def test_validation_rejects_bad_input(client):
    assert client.post(f"{API}/transactions", headers=INGEST, json={**normal(), "amount": "-5"}).status_code == 422
    assert client.post(f"{API}/transactions", headers=INGEST, json={**normal(), "channel": "fax"}).status_code == 422


def test_takeover_burst_raises_alert_with_explanation_and_case_workflow(client, admin):
    seed_history(client)
    normal_scores = [t["prediction"]["risk_score"] for t in client.get(f"{API}/transactions", headers=admin).json()["items"]]

    results = [client.post(f"{API}/transactions", headers=INGEST, json=takeover(k=k)).json() for k in range(4)]
    fraud_scores = [r["transaction"]["prediction"]["risk_score"] for r in results]
    assert max(fraud_scores) > max(normal_scores)
    alert_ids = [r["alert_id"] for r in results if r["alert_id"]]
    assert alert_ids, f"expected at least one alert, scores={fraud_scores}"

    alert = client.get(f"{API}/alerts/{alert_ids[-1]}", headers=admin).json()
    pred = alert["transaction"]["prediction"]
    assert pred["explanation"]["contributions"], "alerts must carry an explanation"
    assert any("crypto" in r for r in pred["reasons"]) and any("average" in r for r in pred["reasons"])
    case = alert["case"]
    assert case["status"] == "open" and case["history"][0]["event"] == "case_opened"

    me = client.get(f"{API}/auth/me", headers=admin).json()
    r = client.patch(f"{API}/cases/{case['id']}", headers=admin, json={"assigned_to": me["id"], "status": "under_review"})
    assert r.status_code == 200 and r.json()["assignee"]["id"] == me["id"]
    r = client.patch(f"{API}/cases/{case['id']}", headers=admin,
                     json={"status": "confirmed_fraud", "note": "Customer confirmed they did not make this payment"})
    body = r.json()
    assert body["closed_at"] is not None
    assert [e["event"] for e in body["history"]] == ["case_opened", "assigned", "status_changed", "status_changed", "note"]

    alert = client.get(f"{API}/alerts/{alert_ids[-1]}", headers=admin).json()
    assert alert["status"] == "closed" and alert["transaction"]["label"] == "fraud"

    metrics = client.get(f"{API}/models/metrics", headers=admin).json()
    assert metrics["active"]["is_active"] and metrics["live"]["confirmed_fraud"] == 1
    assert metrics["live"]["alert_precision"] == 1.0

    risk = client.get(f"{API}/analytics/risk", headers=admin).json()
    assert risk["total_transactions"] == 16 and sum(risk["by_level"].values()) == 16


def test_predict_does_not_store(client, admin):
    r = client.post(f"{API}/predict", headers=admin, json=takeover())
    assert r.status_code == 200
    out = r.json()
    assert out["explanation"]["method"] in ("shap", "occlusion")
    assert out["features"]["is_international"] == 1
    assert client.get(f"{API}/transactions", headers=admin).json()["total"] == 0


def test_websocket_receives_live_alerts(client, admin):
    seed_history(client)
    token = admin["Authorization"].split()[1]
    with client.websocket_connect(f"{API}/ws/alerts?token={token}") as ws:
        assert ws.receive_json()["type"] == "connected"
        alert_id = None
        for k in range(6):
            alert_id = client.post(f"{API}/transactions", headers=INGEST, json=takeover(k=k)).json()["alert_id"]
            if alert_id:
                break
        assert alert_id is not None
        msg = ws.receive_json()
        assert msg["type"] == "alert.created" and msg["alert"]["id"] == alert_id


def test_websocket_rejects_bad_token(client):
    import pytest
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"{API}/ws/alerts?token=nope") as ws:
            ws.receive_json()
