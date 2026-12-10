"""Smoke tests for the Flask API (Member 4)."""
import pytest


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SIP_RUNTIME_DIR", str(tmp_path))
    import importlib

    import sip_assistant.config as cfg
    importlib.reload(cfg)
    import app as app_module
    importlib.reload(app_module)
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_health(client):
    assert client.get("/api/health").get_json() == {"status": "ok"}


def test_chat_round_trip_keeps_session(client):
    r1 = client.post("/api/chat", json={"message": "I want to plan for retirement"}).get_json()
    assert r1["state"]["slots"]["goal_type"] == "retirement"
    r2 = client.post("/api/chat", json={"session_id": r1["session_id"], "message": "20 years"}).get_json()
    assert r2["session_id"] == r1["session_id"]
    assert r2["state"]["slots"]["horizon_months"] == 240


def test_empty_message_rejected(client):
    assert client.post("/api/chat", json={"message": "  "}).status_code == 400
