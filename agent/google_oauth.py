"""Google's side of the sign-in redirect: authorization URL and code exchange.

Authorization-code flow with PKCE. The client secret stays on the agent; the
browser only ever sees the one-time code.
"""

import asyncio
import base64
import hashlib
from typing import Optional
from urllib.parse import urlencode

from .config import settings

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CALLBACK_PATH = "/auth/google/callback"


def missing_settings() -> list[str]:
    """Names of the settings the redirect flow still needs."""
    needed = {
        "DORIS_GOOGLE_CLIENT_ID": settings.google_client_id,
        "DORIS_GOOGLE_CLIENT_SECRET": settings.google_client_secret,
        "DORIS_PORTAL_URL": settings.portal_url,
    }
    return [name for name, value in needed.items() if not value]


def redirect_uri() -> str:
    """Must match an authorized redirect URI on the Google client exactly."""
    return settings.portal_url.rstrip("/") + CALLBACK_PATH


def authorization_url(state: str, verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
        "code_challenge_method": "S256",
        # Otherwise a rejected account is reused silently on the next try
        "prompt": "select_account",
    }
    if settings.allowed_domain:
        # Only a hint for Google's account chooser; the callback enforces it
        params["hd"] = settings.allowed_domain
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _exchange_sync(code: str, verifier: str) -> Optional[str]:
    # Lazy for the same reason as auth._verify_sync
    import requests

    resp = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": redirect_uri(),
        },
        timeout=10,
    )
    body = resp.json()
    if resp.status_code != 200:
        # Google's error code (e.g. invalid_client) names the problem and
        # holds no secrets; the rest of the body isn't logged
        raise RuntimeError(f"Google answered {resp.status_code}: {body.get('error')}")
    return body.get("id_token")


async def exchange_code(code: str, verifier: str) -> Optional[str]:
    """Trade an authorization code for the account's Google ID token."""
    return await asyncio.to_thread(_exchange_sync, code, verifier)
