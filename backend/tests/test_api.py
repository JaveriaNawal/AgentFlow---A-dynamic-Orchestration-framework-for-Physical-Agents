"""API smoke tests. These do not need PostgreSQL or Redis to be running."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["name"] == "AgentFlow"


def test_list_providers():
    r = client.get("/models/providers")
    assert r.status_code == 200
    assert "ollama" in r.json()["providers"]


def test_unknown_provider_returns_400():
    r = client.post("/models/test", json={"provider": "nope"})
    assert r.status_code == 400
