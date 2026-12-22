import base64
import json
import time

import pytest
from fastapi.testclient import TestClient

from agent import auth
from agent.config import settings
from agent.main import app

GOOGLE_TOKEN = "google-id-token-for-tests"


def google_claims(token, *_):
    if token != GOOGLE_TOKEN:
        raise ValueError("bad token")
    return {
        "email": "Staff@Example.org",
        "email_verified": True,
        "name": "Staff Member",
        "picture": "https://example.com/p.png",
        "exp": time.time() + 3600,
    }


@pytest.fixture
async def client(monkeypatch, cache):
    monkeypatch.setattr(settings, "api_key", "")
    monkeypatch.setattr(settings, "readonly_api_key", "")
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "allowed_emails", ["boss@example.org"])
    monkeypatch.setattr(settings, "session_secret", "session-secret-for-tests")
    monkeypatch.setattr(settings, "session_hours", 12)
    monkeypatch.setattr(auth, "_verify_sync", google_claims)
    monkeypatch.setattr(auth, "_token_cache", {})
    monkeypatch.setattr("agent.services.cache.cache_service", cache)
    monkeypatch.setattr("agent.routers.scopes.cache_service", cache)
    monkeypatch.setattr("agent.routers.users.cache_service", cache)
    await cache.add_user("staff@example.org", False, added_by="test")
    return TestClient(app)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def payload(token):
    body = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def start_session(client):
    resp = client.post("/auth/session", headers=bearer(GOOGLE_TOKEN))
    assert resp.status_code == 200
    return resp.json()


def test_google_token_mints_twelve_hour_session(client):
    body = start_session(client)
    claims = payload(body["token"])
    assert claims["email"] == "staff@example.org"
    assert claims["name"] == "Staff Member"
    assert claims["picture"] == "https://example.com/p.png"
    assert claims["exp"] == body["expires_at"]
    assert abs(claims["exp"] - (time.time() + 12 * 3600)) < 5


def test_session_token_authenticates(client):
    token = start_session(client)["token"]
    assert client.get("/scopes", headers=bearer(token)).status_code == 200
    me = client.get("/users/me", headers=bearer(token)).json()
    assert me["email"] == "staff@example.org"
    assert me["is_admin"] is False


def test_session_cannot_mint_another_session(client):
    token = start_session(client)["token"]
    assert client.post("/auth/session", headers=bearer(token)).status_code == 403


def test_tampered_session_is_rejected(client):
    header, _, sig = start_session(client)["token"].split(".")
    forged = {"iss": "doris", "email": "boss@example.org", "exp": time.time() + 3600}
    body = base64.urlsafe_b64encode(json.dumps(forged).encode()).rstrip(b"=").decode()
    assert client.get("/scopes", headers=bearer(f"{header}.{body}.{sig}")).status_code == 401


def test_expired_session_is_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "session_hours", -1)
    token = start_session(client)["token"]
    assert client.get("/scopes", headers=bearer(token)).status_code == 401


def test_session_from_other_secret_is_rejected(client, monkeypatch):
    token = start_session(client)["token"]
    monkeypatch.setattr(settings, "session_secret", "rotated")
    assert client.get("/scopes", headers=bearer(token)).status_code == 401


async def test_removed_user_loses_session_immediately(client, cache):
    token = start_session(client)["token"]
    await cache.remove_user("staff@example.org")
    assert client.get("/scopes", headers=bearer(token)).status_code == 401


def test_unknown_google_token_cannot_start_session(client):
    assert client.post("/auth/session", headers=bearer("nope")).status_code == 401


def test_api_key_cannot_start_session(client, monkeypatch):
    monkeypatch.setattr(settings, "api_key", "admin-key")
    resp = client.post("/auth/session", headers={"X-API-Key": "admin-key"})
    assert resp.status_code == 403
