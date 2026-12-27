from fastapi import HTTPException, Request


def require_admin(request: Request) -> dict:
    """The caller's identity, or a 403 if they aren't an admin.

    Call it from a route, or add it as a dependency.
    """
    user = getattr(request.state, "user", None)
    if not user or not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user
