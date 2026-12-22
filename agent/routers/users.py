import re

from fastapi import APIRouter, HTTPException, Request

from ..config import settings
from ..models import User, UserCreate, CurrentUser
from ..services.cache import cache_service

router = APIRouter(prefix="/users", tags=["users"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _env_emails() -> set[str]:
    return {e.lower() for e in settings.allowed_emails}


def _require_admin(request: Request) -> dict:
    user = getattr(request.state, "user", None)
    if not user or not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


@router.get("/me", response_model=CurrentUser)
async def get_me(request: Request):
    """Identity of the current caller (drives admin UI visibility)."""
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return CurrentUser(**user)


@router.get("", response_model=list[User])
async def list_users(request: Request):
    """All portal users: env-configured admins plus the managed list."""
    _require_admin(request)
    env = _env_emails()
    result = [User(email=e, is_admin=True, source="env") for e in sorted(env)]
    for row in await cache_service.list_users():
        if row["email"] in env:
            continue
        result.append(
            User(
                email=row["email"],
                is_admin=bool(row["is_admin"]),
                source="list",
                added_by=row["added_by"],
                added_at=row["added_at"],
            )
        )
    return result


@router.post("", response_model=User, status_code=201)
async def add_user(body: UserCreate, request: Request):
    """Add (or update the role of) a portal user."""
    admin = _require_admin(request)
    email = body.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail=f"Invalid email: {body.email}")
    if email in _env_emails():
        raise HTTPException(
            status_code=400,
            detail="Already an admin via DORIS_ALLOWED_EMAILS",
        )
    await cache_service.add_user(
        email, body.is_admin, added_by=admin.get("email") or admin["auth"]
    )
    row = await cache_service.get_user(email)
    return User(
        email=row["email"],
        is_admin=bool(row["is_admin"]),
        source="list",
        added_by=row["added_by"],
        added_at=row["added_at"],
    )


@router.delete("/{email}", status_code=204)
async def remove_user(email: str, request: Request):
    """Remove a portal user from the managed list."""
    admin = _require_admin(request)
    email = email.strip().lower()
    if email in _env_emails():
        raise HTTPException(
            status_code=400,
            detail="Managed via DORIS_ALLOWED_EMAILS on the agent",
        )
    if admin.get("email") == email:
        raise HTTPException(status_code=400, detail="You cannot remove yourself")
    await cache_service.remove_user(email)
