import asyncio
import logging
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .auth import verify_google_token, verify_session, resolve_user
from .config import settings
from .routers import auth as auth_router, scopes, leases, health, sync, history, reservations, oui, search, users, devices, ips
from .services.audit_tailer import audit_tailer
from .services.cache import cache_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)


async def _sync_loop():
    """Background full-sync (reconciliation) loop.

    Cadence is re-evaluated every minute: the long interval while the
    audit-log tailer is applying changes incrementally, the tighter
    fallback interval whenever it isn't — so a tailer failure mid-cycle
    shortens the wait without a restart.
    """
    elapsed = 0
    while True:
        await asyncio.sleep(60)
        elapsed += 60
        interval_minutes = (
            settings.sync_interval_minutes
            if audit_tailer.healthy
            else settings.sync_fallback_interval_minutes
        )
        if elapsed < interval_minutes * 60:
            continue
        elapsed = 0
        try:
            await cache_service.sync()
        except Exception:
            logger.exception("Background sync failed")


async def _stats_loop():
    """Cheap periodic scope-statistics refresh between full syncs.

    Also the config-drift tripwire: a scope appearing or vanishing from
    the statistics triggers a full sync.
    """
    interval = settings.stats_refresh_minutes * 60
    while True:
        await asyncio.sleep(interval)
        try:
            if await cache_service.refresh_statistics():
                logger.info("Scope set changed outside Doris; running full sync")
                await cache_service.sync()
        except Exception:
            logger.exception("Statistics refresh failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await cache_service.init()

    if settings.sync_on_startup:
        try:
            await cache_service.sync()
        except Exception:
            logger.exception("Startup sync failed — cache may be stale")

    tasks = [asyncio.create_task(_sync_loop())]
    if settings.stats_refresh_minutes > 0:
        tasks.append(asyncio.create_task(_stats_loop()))
    audit_tailer.start()
    yield
    await audit_tailer.stop()
    for task in tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    await cache_service.close()


app = FastAPI(
    title="Doris Agent",
    description="REST API for Windows DHCP Server data",
    version="0.9.1",
    lifespan=lifespan,
)

# Paths that never require auth. /health exposes no DHCP data and
# stays open so monitoring probes and the UI's connectivity badge work.
# The /auth/google routes are how a browser gets credentials at all.
_PUBLIC_PATHS = {
    "/health",
    "/auth/google",
    "/auth/google/callback",
    "/auth/google/session",
}

# What the read-only API key may do: read DHCP data, nothing else. User
# management stays off-limits even for GET.
_READONLY_METHODS = {"GET", "HEAD", "OPTIONS"}


def _readonly_forbidden(request: Request) -> bool:
    path = request.url.path
    return (
        request.method not in _READONLY_METHODS
        or path == "/users"
        or path.startswith("/users/")
    )


@app.middleware("http")
async def require_auth(request: Request, call_next):
    """Require an API key or a valid Google ID token when configured.

    With neither api_key nor google_client_id set, the API is open
    (original behavior). With either set, a request must present a
    matching X-API-Key header or a verified, authorized Google Bearer
    token, or a session token the agent issued after Google sign-in. The
    caller's identity lands on request.state.user so routes
    (e.g. /users) can enforce admin access.

    readonly_api_key is a second X-API-Key limited to GET/HEAD/OPTIONS
    outside /users, for integrations that only read DHCP data.
    """
    request.state.user = None
    if request.method == "OPTIONS" or request.url.path in _PUBLIC_PATHS:
        return await call_next(request)

    if not (settings.api_key or settings.readonly_api_key or settings.google_client_id):
        request.state.user = {"email": None, "is_admin": True, "auth": "open"}
        return await call_next(request)

    provided = request.headers.get("x-api-key", "")
    if provided and settings.api_key:
        if secrets.compare_digest(provided, settings.api_key):
            request.state.user = {"email": None, "is_admin": True, "auth": "api_key"}
            return await call_next(request)

    if provided and settings.readonly_api_key:
        if secrets.compare_digest(provided, settings.readonly_api_key):
            if _readonly_forbidden(request):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Read-only API key cannot perform this request"},
                )
            request.state.user = {"email": None, "is_admin": False, "auth": "api_key_readonly"}
            return await call_next(request)

    if settings.google_client_id:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:]
            # Session tokens are checked locally; anything else is
            # treated as a Google ID token. Either way the account is
            # re-authorized per request, so removing a user takes effect
            # immediately.
            auth_kind = "session"
            email = verify_session(token)
            if not email:
                auth_kind = "google"
                email = await verify_google_token(token)
            if email:
                user = await resolve_user(email)
                if user:
                    request.state.user = {**user, "auth": auth_kind}
                    return await call_next(request)

    return JSONResponse(
        status_code=401,
        content={"detail": "Invalid or missing credentials"},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth_router.router)
app.include_router(scopes.router)
app.include_router(leases.router)
app.include_router(reservations.router)
app.include_router(history.router)
app.include_router(oui.router)
app.include_router(search.router)
app.include_router(sync.router)
app.include_router(users.router)
app.include_router(devices.router)
app.include_router(ips.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "agent.main:app",
        host=settings.host,
        port=settings.port,
        log_level="info",
    )
