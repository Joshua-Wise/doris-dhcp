import base64
import datetime
import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from agent import auth, google_oauth
from agent.config import settings
from agent.main import app

PORTAL = "https://doris.example.org"
SECRET = "client-secret-for-tests"


class FakeGoogle:
    """The token endpoint and ID token check, with a configurable account."""

    def __init__(self):
        self.exchanges = []
        self.claims = {
            "email": "Staff@Example.org",
            "email_verified": True,
            "hd": "example.org",
            "name": "Staff Member",
            "exp": time.time() + 3600,
        }
        self.exchange_error = None

    def exchange(self, code, verifier):
        self.exchanges.append((code, verifier))
        if self.exchange_error:
            raise self.exchange_error
        return "id-token"

    def verify(self, token):
        if isinstance(self.claims, Exception):
            raise self.claims
        return self.claims


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(google_oauth, "_exchange_sync", fake.exchange)
    monkeypatch.setattr(auth, "_verify_sync", fake.verify)
    monkeypatch.setattr(auth, "_token_cache", {})
    return fake


@pytest.fixture
async def client(monkeypatch, cache, google):
    for name, value in {
        "api_key": "",
        "readonly_api_key": "",
        "google_client_id": "client-id",
        "google_client_secret": SECRET,
        "allowed_emails": ["boss@example.org"],
        "allowed_domain": "",
        "portal_url": PORTAL + "/",
        "session_secret": "session-secret-for-tests",
        "session_hours": 12,
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr("agent.services.cache.cache_service", cache)
    monkeypatch.setattr("agent.routers.scopes.cache_service", cache)
    await cache.add_user("staff@example.org", False, added_by="test")
    return TestClient(app, base_url=PORTAL, follow_redirects=False)


def start(client):
    """Begin a sign-in; return the query Google was sent."""
    resp = client.get("/auth/google")
    assert resp.status_code == 303
    url = urlsplit(resp.headers["location"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == google_oauth.AUTHORIZE_URL
    return {k: v[0] for k, v in parse_qs(url.query).items()}


def finish(client, **params):
    resp = client.get("/auth/google/callback", params=params)
    assert resp.status_code == 303
    return resp


def sign_in(client):
    return finish(client, state=start(client)["state"], code="one-time-code")


def assert_no_session(client):
    assert client.post("/auth/google/session").status_code == 401


def test_start_sends_the_browser_to_google(client):
    resp = client.get("/auth/google")
    cookie = resp.headers["set-cookie"]
    for attribute in ("HttpOnly", "Secure", "SameSite=lax", "Path=/auth/google"):
        assert attribute in cookie
    assert SECRET not in resp.headers["location"]

    query = start(client)
    assert query["client_id"] == "client-id"
    assert query["redirect_uri"] == f"{PORTAL}/auth/google/callback"
    assert query["response_type"] == "code"
    assert query["code_challenge_method"] == "S256"


def test_successful_sign_in_gives_the_ui_a_session(client, google):
    query = start(client)
    resp = finish(client, state=query["state"], code="one-time-code")
    assert resp.headers["location"] == "/login?signin=complete"

    # PKCE: the verifier sent to Google matches the earlier challenge
    [(code, verifier)] = google.exchanges
    digest = hashlib.sha256(verifier.encode()).digest()
    assert code == "one-time-code"
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == query["code_challenge"]

    token = client.post("/auth/google/session").json()["token"]
    bearer = {"Authorization": f"Bearer {token}"}
    assert client.get("/scopes", headers=bearer).status_code == 200
    me = client.get("/users/me", headers=bearer).json()
    assert me["email"] == "staff@example.org"
    assert me["is_admin"] is False

    # Collected once, and the state can't be replayed
    assert_no_session(client)
    replay = finish(client, state=query["state"], code="one-time-code")
    assert replay.headers["location"] == "/login?error=state"


def test_bootstrap_admin_can_sign_in(client, google):
    google.claims["email"] = "boss@example.org"
    assert sign_in(client).headers["location"] == "/login?signin=complete"


def test_user_not_on_the_list_is_refused(client, google):
    google.claims["email"] = "stranger@example.org"
    assert sign_in(client).headers["location"] == "/login?error=not_allowed"
    assert_no_session(client)


@pytest.mark.parametrize("hd", ["other.example", None])
def test_wrong_domain_is_refused(client, google, monkeypatch, hd):
    monkeypatch.setattr(settings, "allowed_domain", "Example.org")
    # On the user list, so only the domain is wrong
    google.claims["hd"] = hd
    assert sign_in(client).headers["location"] == "/login?error=not_allowed"
    assert_no_session(client)
    # The older sign-in route applies the same rule
    bearer = {"Authorization": "Bearer id-token"}
    assert client.post("/auth/session", headers=bearer).status_code == 401


def test_right_domain_is_accepted(client, monkeypatch):
    monkeypatch.setattr(settings, "allowed_domain", "Example.org")
    assert sign_in(client).headers["location"] == "/login?signin=complete"


@pytest.mark.parametrize("state", ["wrong", "", "é"])
def test_bad_state_is_refused(client, google, state):
    start(client)
    resp = finish(client, state=state, code="one-time-code")
    assert resp.headers["location"] == "/login?error=state"
    assert google.exchanges == []
    assert_no_session(client)


def test_callback_in_another_browser_is_refused(client, google):
    state = start(client)["state"]
    other = TestClient(app, base_url=PORTAL, follow_redirects=False)
    assert finish(other, state=state, code="c").headers["location"] == "/login?error=state"
    assert google.exchanges == []


def test_cancelling_at_google(client):
    resp = finish(client, state=start(client)["state"], error="access_denied")
    assert resp.headers["location"] == "/login?error=denied"


def test_failed_code_exchange(client, google):
    google.exchange_error = RuntimeError("invalid_grant")
    assert sign_in(client).headers["location"] == "/login?error=failed"
    assert_no_session(client)


def test_invalid_id_token(client, google):
    google.claims = ValueError("Token has wrong audience")
    assert sign_in(client).headers["location"] == "/login?error=failed"
    assert_no_session(client)


def test_rejected_id_token_is_logged(client, google, caplog):
    google.claims = ValueError("Token used too early")
    sign_in(client)
    assert "Google token rejected: Token used too early" in caplog.text


@pytest.fixture
def sign_token(monkeypatch):
    """Sign ID tokens that Google's own library accepts as genuine."""
    from google.oauth2 import id_token

    key = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    day = datetime.timedelta(days=1)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - day)
        .not_valid_after(now + day)
        .sign(key, hashes.SHA256())
        .public_bytes(serialization.Encoding.PEM)
        .decode()
    )
    monkeypatch.setattr(id_token, "_fetch_certs", lambda *_: {"k": cert})
    monkeypatch.setattr(settings, "google_client_id", "client-id")

    def encode(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    def sign(issued_at):
        header = {"alg": "RS256", "kid": "k"}
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "client-id",
            "iat": int(issued_at),
            "exp": int(issued_at) + 3600,
        }
        body = ".".join(encode(json.dumps(part).encode()) for part in (header, claims))
        signature = key.sign(body.encode(), padding.PKCS1v15(), hashes.SHA256())
        return f"{body}.{encode(signature)}"

    return sign


def test_slightly_slow_server_clock_is_tolerated(sign_token):
    assert auth._verify_sync(sign_token(time.time() + 3))["aud"] == "client-id"


@pytest.mark.parametrize("offset", [60, -3700])
def test_future_and_expired_tokens_are_rejected(sign_token, offset):
    with pytest.raises(ValueError):
        auth._verify_sync(sign_token(time.time() + offset))


def test_unverified_email(client, google):
    google.claims["email_verified"] = False
    assert sign_in(client).headers["location"] == "/login?error=failed"


@pytest.mark.parametrize("name", ["google_client_id", "google_client_secret", "portal_url"])
def test_missing_setting_is_reported(client, monkeypatch, name):
    monkeypatch.setattr(settings, name, "")
    resp = client.get("/auth/google")
    assert resp.headers["location"] == "/login?error=not_configured"
