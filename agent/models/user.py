from pydantic import BaseModel
from typing import Optional


class User(BaseModel):
    """A portal user allowed to sign in with Google."""

    email: str
    is_admin: bool = False
    source: str = "list"  # "env" (DORIS_ALLOWED_EMAILS) or "list" (users table)
    added_by: Optional[str] = None
    added_at: Optional[str] = None


class UserCreate(BaseModel):
    """Request body for adding a portal user."""

    email: str
    is_admin: bool = False


class CurrentUser(BaseModel):
    """The identity of the current request's caller."""

    email: Optional[str] = None
    is_admin: bool = False
    auth: str  # "google", "api_key", or "open"
