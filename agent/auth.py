import asyncio
import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from typing import Optional

from .config import settings

logger = logging.getLogger(__name__)

# Verified-token cache: token -> (expiry timestamp, profile). Google ID
# tokens are re-sent on every request; signature verification is CPU
# work we only need to do once per token.
_token_cache: dict[str, tuple[float, dict]] = {}
_CACHE_MAX = 256

# A token arrives within a second of Google issuing it, so without some
# tolerance a server clock running even slightly slow rejects it as "used
# too early".
_CLOCK_SKEW_SECONDS = 10


def _prune_cache(now: float) -> None:
    if len(_token_cache) < _CACHE_MAX:
        return
    for token, (exp, _) in list(_token_cache.items()):
        if exp <= now:
            del _token_cache[token]


def _verify_sync(token: str) -> Optional[dict]:
    """Verify signature/audience/issuer/expiry against Google's certs.

    Imported lazily so agents that don't use Google auth never need the
    google-auth package installed.
    """
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    return google_id_token.verify_oauth2_token(
        token,
        google_requests.Request(),
        settings.google_client_id,
        clock_skew_in_seconds=_CLOCK_SKEW_SECONDS,
    )


async def verify_google_profile(
    token: str, log_level: int = logging.DEBUG
) -> Optional[dict]:
    """Validate a Google ID token; return {email, name, picture} or None.

    Accepts only tokens issued for our client ID with a verified email.
    This is authentication only — resolve_user() decides whether that
    account may use the API. Rejections are logged at log_level: quietly by
    default, since any request can carry a junk token.
    """
    now = time.time()
    cached = _token_cache.get(token)
    if cached and cached[0] > now:
        return cached[1]

    try:
        claims = await asyncio.to_thread(_verify_sync, token)
    except Exception as exc:
        logger.log(log_level, "Google token rejected: %s", exc)
        return None

    if not claims.get("email_verified"):
        return None

    profile = {
        "email": (claims.get("email") or "").lower(),
        "name": claims.get("name"),
        "picture": claims.get("picture"),
        # Google Workspace domain; absent for personal accounts
        "hd": (claims.get("hd") or "").lower(),
    }
    _prune_cache(now)
    _token_cache[token] = (float(claims.get("exp", now)), profile)
    return profile


def domain_allowed(profile: dict) -> bool:
    """Whether the account passes DORIS_ALLOWED_DOMAIN (empty = any)."""
    domain = settings.allowed_domain.strip().lower()
    return not domain or profile.get("hd") == domain


async def verify_google_token(token: str) -> Optional[str]:
    """Validate a Google ID token; return the email if genuine, else None."""
    profile = await verify_google_profile(token)
    return profile["email"] if profile and domain_allowed(profile) else None


# --- Agent-issued sessions ----------------------------------------------
# Google ID tokens expire after an hour, so a sign-in ends with a
# longer-lived session token signed here (HS256 JWT, so the UI can read
# exp/name/picture). Without a configured secret, a
# per-process one is used and sessions end when the agent restarts.

_SESSION_ISSUER = "doris"
_fallback_secret = secrets.token_bytes(32)


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


_SESSION_HEADER = _b64encode(
    json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode()
)


def _session_key() -> bytes:
    if settings.session_secret:
        return settings.session_secret.encode()
    return _fallback_secret


def _sign(signing_input: str) -> str:
    digest = hmac.new(_session_key(), signing_input.encode(), hashlib.sha256).digest()
    return _b64encode(digest)


def issue_session(profile: dict) -> tuple[str, int]:
    """Sign a session token for a Google-verified profile; return (token, exp)."""
    now = int(time.time())
    exp = now + int(settings.session_hours * 3600)
    payload = {
        "iss": _SESSION_ISSUER,
        "email": profile["email"],
        "name": profile.get("name"),
        "picture": profile.get("picture"),
        "iat": now,
        "exp": exp,
    }
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{_SESSION_HEADER}.{body}"
    return f"{signing_input}.{_sign(signing_input)}", exp


def verify_session(token: str) -> Optional[str]:
    """Return the email from a valid, unexpired session token, else None.

    Google tokens fail the header check, so callers can try this first.
    """
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != _SESSION_HEADER:
        return None
    signing_input = f"{parts[0]}.{parts[1]}"
    if not hmac.compare_digest(parts[2], _sign(signing_input)):
        return None
    try:
        payload = json.loads(_b64decode(parts[1]))
    except ValueError:
        return None
    if payload.get("iss") != _SESSION_ISSUER or payload.get("exp", 0) <= time.time():
        return None
    return payload.get("email") or None


async def resolve_user(email: str) -> Optional[dict]:
    """Authorize a verified Google account; return its identity or None.

    Emails in DORIS_ALLOWED_EMAILS are permanent admins (the
    bootstrap); everyone else is checked against the users table
    managed from the UI. If neither is configured at all, any verified
    account is accepted as an admin so a fresh install isn't locked out.
    """
    from .services.cache import cache_service

    if email in {e.lower() for e in settings.allowed_emails}:
        return {"email": email, "is_admin": True, "auth": "google"}

    row = await cache_service.get_user(email)
    if row:
        return {"email": email, "is_admin": bool(row["is_admin"]), "auth": "google"}

    if not settings.allowed_emails and await cache_service.count_users() == 0:
        return {"email": email, "is_admin": True, "auth": "google"}

    logger.warning("Google account not authorized: %s", email)
    return None
