import pytest
from fastapi.testclient import TestClient

from agent.auth import issue_session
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


# --- Scope state is for admins; leases and reservations are for every user ---

STANDARD_USER = "user@example.com"
LISTED_ADMIN = "admin@example.com"


class RecordingDhcp:
    """Records the writes that reach the DHCP server."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        async def record(*args, **kwargs):
            self.calls.append(name)
            if name == "add_reservation":
                return {
                    "IPAddress": kwargs["ip_address"],
                    "ScopeId": kwargs["scope_id"],
                    "ClientId": kwargs["client_id"],
                }

        return record


@pytest.fixture
def dhcp_writes(monkeypatch):
    dhcp = RecordingDhcp()
    for module in ("scopes", "leases", "reservations", "_replication"):
        monkeypatch.setattr(f"agent.routers.{module}.dhcp_service", dhcp)
    return dhcp


@pytest.fixture
async def signed_in(client, cache, synced, monkeypatch):
    """Headers for a signed-in user, by email."""
    monkeypatch.setattr(settings, "google_client_id", "client-id-for-tests")
    monkeypatch.setattr(settings, "allowed_emails", ["bootstrap@example.com"])
    monkeypatch.setattr("agent.services.cache.cache_service", cache)
    await cache.add_user(STANDARD_USER, False, added_by="test")
    await cache.add_user(LISTED_ADMIN, True, added_by="test")

    def headers(email):
        token, _ = issue_session({"email": email})
        return {"Authorization": f"Bearer {token}"}

    return headers


@pytest.mark.parametrize("state", ["Active", "Inactive"])
async def test_standard_user_cannot_change_scope_state(
    client, signed_in, dhcp_writes, state
):
    resp = client.post(
        "/scopes/10.1.0.0/state", headers=signed_in(STANDARD_USER), json={"state": state}
    )
    assert resp.status_code == 403
    assert resp.json()["detail"] == "Admin access required"
    assert dhcp_writes.calls == []


@pytest.mark.parametrize("email", [LISTED_ADMIN, "bootstrap@example.com"])
async def test_admin_can_change_scope_state(client, signed_in, dhcp_writes, email):
    resp = client.post(
        "/scopes/10.1.0.0/state", headers=signed_in(email), json={"state": "Inactive"}
    )
    assert resp.status_code == 204
    assert dhcp_writes.calls == ["set_scope_state", "replicate_scope"]


async def test_admin_key_can_change_scope_state(client, synced, dhcp_writes):
    resp = client.post(
        "/scopes/10.1.0.0/state", headers=admin(), json={"state": "Inactive"}
    )
    assert resp.status_code == 204
    assert "set_scope_state" in dhcp_writes.calls


async def test_losing_admin_takes_effect_on_the_next_request(
    client, cache, signed_in, dhcp_writes
):
    headers = signed_in(LISTED_ADMIN)
    await cache.add_user(LISTED_ADMIN, False, added_by="test")
    resp = client.post(
        "/scopes/10.1.0.0/state", headers=headers, json={"state": "Inactive"}
    )
    assert resp.status_code == 403
    assert dhcp_writes.calls == []


async def test_standard_user_still_manages_leases_and_reservations(
    client, signed_in, dhcp_writes
):
    headers = signed_in(STANDARD_USER)
    created = client.post(
        "/reservations",
        headers=headers,
        json={
            "scope_id": "10.1.0.0",
            "ip_address": "10.1.0.30",
            "client_id": "AA-BB-CC-DD-EE-03",
            "name": "printer",
        },
    )
    deleted = client.delete("/reservations/10.1.0.0/10.1.0.30", headers=headers)
    released = client.delete("/leases/10.1.0.0/10.1.0.20", headers=headers)
    assert [r.status_code for r in (created, deleted, released)] == [201, 204, 204]
    writes = [c for c in dhcp_writes.calls if c != "replicate_scope"]
    assert writes == ["add_reservation", "remove_reservation", "remove_lease"]
