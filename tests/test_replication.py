import pytest
from fastapi.testclient import TestClient

from agent.config import settings
from agent.main import app
from agent.services.dhcp import PowerShellError
from tests.conftest import make_scope, make_stat

KEY = {"X-API-Key": "admin-key-for-tests"}


class FakeWrites:
    """Stands in for dhcp_service in the routers: records writes and
    replication calls; replication can be set to fail."""

    def __init__(self):
        self.calls = []
        self.replication_error = None

    async def add_reservation(self, **kwargs):
        self.calls.append(("add", kwargs["scope_id"]))
        return {
            "IPAddress": kwargs["ip_address"], "ScopeId": kwargs["scope_id"],
            "ClientId": kwargs["client_id"], "Name": kwargs["name"],
            "Description": kwargs["description"], "Type": "Dhcp",
        }

    async def remove_reservation(self, scope_id, ip_address):
        self.calls.append(("remove", scope_id))

    async def set_scope_state(self, scope_id, state):
        self.calls.append(("state", scope_id))

    async def replicate_scope(self, scope_id):
        self.calls.append(("replicate", scope_id))
        if self.replication_error:
            raise self.replication_error
        return True


@pytest.fixture
async def client(monkeypatch, cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0")]
    await cache.sync()
    writes = FakeWrites()
    monkeypatch.setattr(settings, "api_key", KEY["X-API-Key"])
    monkeypatch.setattr(settings, "google_client_id", "")
    for module in ("reservations", "scopes"):
        monkeypatch.setattr(f"agent.routers.{module}.cache_service", cache)
        monkeypatch.setattr(f"agent.routers.{module}.dhcp_service", writes)
    monkeypatch.setattr("agent.routers._replication.dhcp_service", writes)
    test_client = TestClient(app)
    test_client.writes = writes
    return test_client


RESERVATION = {
    "scope_id": "10.1.0.0", "ip_address": "10.1.0.50",
    "client_id": "aa-bb-cc-dd-ee-50", "name": "printer", "description": "",
}


def test_create_reservation_replicates(client):
    assert client.post("/reservations", json=RESERVATION, headers=KEY).status_code == 201
    assert client.writes.calls == [("add", "10.1.0.0"), ("replicate", "10.1.0.0")]


def test_delete_reservation_replicates(client):
    assert client.delete("/reservations/10.1.0.0/10.1.0.50", headers=KEY).status_code == 204
    assert client.writes.calls == [("remove", "10.1.0.0"), ("replicate", "10.1.0.0")]


def test_scope_state_replicates(client):
    resp = client.post("/scopes/10.1.0.0/state", json={"state": "Inactive"}, headers=KEY)
    assert resp.status_code == 204
    assert client.writes.calls == [("state", "10.1.0.0"), ("replicate", "10.1.0.0")]


def test_failed_replication_says_change_was_saved(client):
    client.writes.replication_error = PowerShellError("failed", stderr="Access is denied")
    resp = client.post("/reservations", json=RESERVATION, headers=KEY)
    assert resp.status_code == 502
    detail = resp.json()["detail"]
    assert detail.startswith("Saved on this server")
    assert "Access is denied" in detail
