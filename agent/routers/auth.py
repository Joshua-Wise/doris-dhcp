from fastapi import APIRouter, HTTPException, Request

from ..auth import issue_session, verify_google_profile

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/session")
async def create_session(request: Request):
    """Trade a Google ID token for a longer-lived agent session token.

    Only a Google token can mint a session, never a session token, so
    every session traces back to a real Google sign-in within the last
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
