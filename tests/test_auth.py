import pytest
from fastapi.testclient import TestClient

from agent.config import settings
from agent.main import app
from tests.conftest import make_lease, make_scope, make_stat

ADMIN_KEY = "admin-key-for-tests"
READONLY_KEY = "readonly-key-for-tests"


@pytest.fixture
def client(monkeypatch, cache):
    """App client with both keys set, backed by an in-memory-style cache.

    No `with` block, so the lifespan (startup sync, tailer) never runs.
    """
    monkeypatch.setattr(settings, "api_key", ADMIN_KEY)
    monkeypatch.setattr(settings, "readonly_api_key", READONLY_KEY)
    monkeypatch.setattr(settings, "google_client_id", "")
    for module in ("scopes", "leases", "users", "sync", "reservations"):
        monkeypatch.setattr(f"agent.routers.{module}.cache_service", cache)
    return TestClient(app)


@pytest.fixture
async def synced(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0", "Busy"), make_scope("10.2.0.0", "Quiet")]
    fake_dhcp.stats = [make_stat("10.1.0.0", in_use=90), make_stat("10.2.0.0", in_use=10)]
    fake_dhcp.leases = {
        "10.1.0.0": [
            make_lease("10.1.0.20", "10.1.0.0", host="lab-pc"),
            make_lease("10.1.0.21", "10.1.0.0", mac="AA-BB-CC-DD-EE-02", host="lab-pc2"),
        ],
    }
    await cache.sync()


def ro(**extra):
    return {"X-API-Key": READONLY_KEY, **extra}


def admin(**extra):
    return {"X-API-Key": ADMIN_KEY, **extra}


def test_readonly_key_can_read_scopes(client):
    resp = client.get("/scopes", headers=ro())
    assert resp.status_code == 200


@pytest.mark.parametrize(
    "method, path",
    [
        ("POST", "/sync"),
        ("DELETE", "/leases/10.1.0.0/10.1.0.20"),
        ("POST", "/reservations"),
        ("POST", "/scopes/10.1.0.0/state"),
        ("GET", "/users"),
        ("GET", "/users/me"),
        ("POST", "/users"),
    ],
)
def test_readonly_key_is_denied_writes_and_users(client, method, path):
    resp = client.request(method, path, headers=ro())
    assert resp.status_code == 403


def test_wrong_key_is_unauthorized(client):
    assert client.get("/scopes", headers={"X-API-Key": "nope"}).status_code == 401


def test_admin_key_unchanged(client):
    assert client.get("/scopes", headers=admin()).status_code == 200
    assert client.get("/users/me", headers=admin()).json()["is_admin"] is True
    # Reaches the route (body validation), not the auth layer
    assert client.post("/reservations", headers=admin(), json={}).status_code == 422


def test_readonly_key_alone_still_requires_auth(client, monkeypatch):
    monkeypatch.setattr(settings, "api_key", "")
    assert client.get("/scopes").status_code == 401
    assert client.get("/scopes", headers=ro()).status_code == 200


async def test_get_single_scope(client, synced):
    resp = client.get("/scopes/10.1.0.0", headers=ro())
    assert resp.status_code == 200
    body = resp.json()
    assert body["Name"] == "Busy"
    assert body["statistics"]["PercentageInUse"] == 90
    assert client.get("/scopes/10.9.0.0", headers=ro()).status_code == 404


async def test_scopes_min_utilization(client, synced):
    resp = client.get("/scopes", params={"min_utilization": 50}, headers=ro())
    assert [s["ScopeId"] for s in resp.json()] == ["10.1.0.0"]
    resp = client.get("/scopes", headers=ro())
    assert len(resp.json()) == 2


async def test_lease_search_exact_hostname(client, synced):
    resp = client.get("/leases/search", params={"hostname": "LAB-PC"}, headers=ro())
    assert [l["IPAddress"] for l in resp.json()] == ["10.1.0.20"]
    # Substring search still matches both
    resp = client.get("/leases/search", params={"q": "lab-pc"}, headers=ro())
    assert len(resp.json()) == 2
    assert client.get("/leases/search", headers=ro()).status_code == 422
