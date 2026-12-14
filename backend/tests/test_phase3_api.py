"""Phase 3 API: routes, persistence of actions, copilot confirmation, access control."""

from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

from app.store.actions_db import ActionError, ActionStore


def _client(monkeypatch, tmp_path, **env):
    monkeypatch.setenv("ACTIONS_DB_PATH", str(tmp_path / "a.sqlite"))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    from app import settings as settings_mod

    settings_mod.get_settings.cache_clear()
    import app.main as main

    main = importlib.reload(main)
    return TestClient(main.app)


@pytest.fixture
def client(monkeypatch, tmp_path):
    return _client(monkeypatch, tmp_path)


def test_model_tasks_never_claim_real_model(client):
    body = client.get("/api/v1/models/tasks").json()
    assert {i["task_id"] for i in body["items"]} >= {
        "churn_prediction",
        "contact_typology",
        "qoe_scoring",
    }
    assert not any(i["real_model_loaded"] for i in body["items"])


def test_integration_model_disabled_is_explicit_503(client):
    r = client.post("/api/v1/inference/integration-test", json={"values": [1, 2, 3, 4]})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "model_unavailable"


def test_invalid_contact_input_422(client):
    r = client.post("/api/v1/contacts/classify", json={"features": {"contact_hour": 1}})
    assert r.status_code == 422


def test_churn_rankings_labelled_synthetic_uncalibrated(client):
    body = client.get("/api/v1/churn/rankings?limit=3").json()
    assert body["source"] == "synthetic" and body["calibrated"] is False
    scores = [i["score"] for i in body["items"]]
    assert scores == sorted(scores, reverse=True)


def test_qoe_is_not_cx_index_and_scores(client):
    body = client.get("/api/v1/qoe/overview").json()
    assert body["is_cx_index"] is False and body["provisional"] is True
    r = client.post("/api/v1/qoe/score", json={"values": {"median_downlink_mbps": 50}}).json()
    assert r["is_cx_index"] is False


def test_action_requires_confirm_and_persists_across_restart(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = {
        "scope": "customer",
        "customer_id": "CUST-000001",
        "title": "Call customer",
        "rationale": "Repeated drops",
    }
    assert c.post("/api/v1/internal-actions", json=payload).status_code == 409
    created = c.post("/api/v1/internal-actions", json={**payload, "confirm": True})
    assert created.status_code == 201
    aid = created.json()["action_id"]
    assert (
        c.patch(f"/api/v1/internal-actions/{aid}", json={"status": "accepted"}).status_code == 409
    )
    ok = c.patch(f"/api/v1/internal-actions/{aid}", json={"status": "accepted", "confirm": True})
    assert ok.status_code == 200
    bad = c.patch(f"/api/v1/internal-actions/{aid}", json={"status": "proposed", "confirm": True})
    assert bad.status_code == 409
    c2 = _client(monkeypatch, tmp_path)  # fresh app instance over same SQLite file
    items = c2.get("/api/v1/internal-actions").json()["items"]
    assert [i["status"] for i in items] == ["accepted"]


def test_store_unknown_and_final_transitions(tmp_path):
    s = ActionStore(tmp_path / "s.sqlite")
    a = s.create(
        {
            "scope": "customer",
            "customer_id": "CUST-000001",
            "title": "t" * 3,
            "rationale": "r" * 3,
            "priority": "low",
            "source": "t",
            "evidence": [],
            "data_mode": "synthetic",
        },
        "tester",
    )
    s.transition(a["action_id"], "dismissed", "tester", None, None)
    with pytest.raises(ActionError):
        s.transition(a["action_id"], "accepted", "tester", None, None)
    with pytest.raises(KeyError):
        s.transition("IA-NOPE", "accepted", "tester", None, None)


def test_copilot_never_mutates_without_confirmation(client):
    r = client.post("/api/v1/copilot/chat", json={"message": "propose action for CUST-000001"})
    body = r.json()
    assert body["mode"] == "deterministic" and body["proposal"]["executed"] is False
    assert client.get("/api/v1/internal-actions").json()["items"] == []
    pid = body["proposal"]["proposal_id"]
    done = client.post("/api/v1/copilot/chat", json={"message": "ok", "confirm_proposal_id": pid})
    assert done.json()["action"]["status"] == "proposed"
    assert len(client.get("/api/v1/internal-actions").json()["items"]) == 1
    again = client.post("/api/v1/copilot/chat", json={"message": "ok", "confirm_proposal_id": pid})
    assert "expired" in again.json()["reply"]
    assert len(client.get("/api/v1/internal-actions").json()["items"]) == 1


def test_explanation_separates_observed_from_model_attribution(client):
    body = client.get("/api/v1/customers/CUST-000001/explanation").json()
    assert "observed_indicators" in body and "model_attribution" in body
    assert client.get("/api/v1/customers/CUST-999999/explanation").status_code == 404


def test_access_token_protects_customer_data(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path, API_ACCESS_TOKEN="x" * 32)
    assert c.get("/api/v1/customers/CUST-000001/explanation").status_code == 401
    ok = c.get("/api/v1/customers/CUST-000001/explanation", headers={"X-Access-Token": "x" * 32})
    assert ok.status_code == 200


@pytest.mark.parametrize("error_type,status,code", [
    ("timeout", 504, "inference_timeout"),
    ("unavailable", 503, "model_unavailable"),
])
def test_integration_gateway_propagates_triton_errors(client, monkeypatch, error_type, status, code):
    from types import SimpleNamespace
    from app import main
    from app.ml.errors import InferenceTimeoutError, ModelUnavailableError

    def fail(_inputs):
        error = InferenceTimeoutError if error_type == "timeout" else ModelUnavailableError
        raise error("Simulated inference dependency failure")

    runtime = main.registry.get("integration_test")
    monkeypatch.setattr(runtime, "feature_names", ("f0", "f1", "f2", "f3"))
    monkeypatch.setattr(runtime, "provider", SimpleNamespace(kind="triton", infer=fail))
    response = client.post("/api/v1/inference/integration-test", json={"values": [1, 2, 3, 4]})
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
