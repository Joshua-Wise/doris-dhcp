import logging
import secrets
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from .. import google_oauth
from ..auth import (
    domain_allowed,
    issue_session,
    resolve_user,
    verify_google_profile,
    verify_session,
)
from ..config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

_COOKIE_PATH = "/auth/google"
# Ties the callback to the browser that started the sign-in: "state.verifier"
_STATE_COOKIE = "doris_oauth"
_STATE_SECONDS = 600
# Carries the new session token from the callback to the UI, which collects
# it with one POST. Keeps the token out of URLs and browser history.
_HANDOFF_COOKIE = "doris_signin"
_HANDOFF_SECONDS = 60


def _set_cookie(response: Response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        path=_COOKIE_PATH,
        httponly=True,
        # Lax, not Strict: the callback arrives as a navigation from Google
        samesite="lax",
        secure=settings.portal_url.lower().startswith("https://"),
    )


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303, headers={"Cache-Control": "no-store"})


def _failed(error: str) -> RedirectResponse:
    """Back to the sign-in page, which has a message for each error code."""
    response = _redirect(f"/login?error={error}")
    response.delete_cookie(_STATE_COOKIE, path=_COOKIE_PATH)
    return response


@router.get("/google")
async def start_google_sign_in():
    """Send the browser to Google to sign in."""
    missing = google_oauth.missing_settings()
    if missing:
        logger.error("Google sign-in needs %s", ", ".join(missing))
        return _failed("not_configured")

    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    response = _redirect(google_oauth.authorization_url(state, verifier))
    _set_cookie(response, _STATE_COOKIE, f"{state}.{verifier}", _STATE_SECONDS)
    return response


@router.get("/google/callback")
async def finish_google_sign_in(
    request: Request,
    state: str = "",
    code: Optional[str] = None,
    error: Optional[str] = None,
):
    """Google sends the browser back here with a one-time code."""
    if google_oauth.missing_settings():
        return _failed("not_configured")

    expected, _, verifier = request.cookies.get(_STATE_COOKIE, "").partition(".")
    if not expected or not secrets.compare_digest(state.encode(), expected.encode()):
        return _failed("state")
    if error or not code:
        return _failed("denied" if error == "access_denied" else "failed")

    try:
        id_token = await google_oauth.exchange_code(code, verifier)
    except Exception as exc:
        logger.error("Google code exchange failed: %s", exc)
        return _failed("failed")

    profile = None
    if id_token:
        profile = await verify_google_profile(id_token, log_level=logging.WARNING)
    if not profile:
        return _failed("failed")
    if not domain_allowed(profile) or not await resolve_user(profile["email"]):
        return _failed("not_allowed")

    session_token, _ = issue_session(profile)
    response = _redirect("/login?signin=complete")
    response.delete_cookie(_STATE_COOKIE, path=_COOKIE_PATH)
    _set_cookie(response, _HANDOFF_COOKIE, session_token, _HANDOFF_SECONDS)
    return response


@router.post("/google/session")
async def collect_session(request: Request, response: Response):
    """Hand the UI the session the callback just created, once."""
    token = request.cookies.get(_HANDOFF_COOKIE, "")
    if not verify_session(token):
        raise HTTPException(status_code=401, detail="No sign-in to complete")
    response.delete_cookie(_HANDOFF_COOKIE, path=_COOKIE_PATH)
    response.headers["Cache-Control"] = "no-store"
    return {"token": token}


@router.post("/session")
async def create_session(request: Request):
    """Trade a Google ID token for a longer-lived agent session token.

    Used by UIs older than v0.9.0, which signed in with Google's in-page
    button. Only a Google token can mint a session, never a session token,
    so every session traces back to a real Google sign-in within the last
    DORIS_SESSION_HOURS.
    """
    user = getattr(request.state, "user", None)
    if not user or user.get("auth") != "google":
        raise HTTPException(status_code=403, detail="Sign in with Google to start a session")

    # The middleware just verified this token, so this is a cache hit
    token = request.headers.get("authorization", "")[7:]
    profile = await verify_google_profile(token)
    if not profile:
        raise HTTPException(status_code=401, detail="Invalid Google token")

    session_token, exp = issue_session(profile)
    return {"token": session_token, "expires_at": exp}
