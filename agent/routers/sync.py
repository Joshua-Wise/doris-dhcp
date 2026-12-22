from fastapi import APIRouter

from ..models import SyncStatus, SyncResult
from ..services.audit_tailer import audit_tailer
from ..services.cache import cache_service

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/status", response_model=SyncStatus)
async def sync_status():
    """Get the current sync status."""
    return SyncStatus(
        **cache_service.get_sync_status(),
        **audit_tailer.get_status(),
    )


@router.post("", response_model=SyncResult)
async def trigger_sync():
    """Trigger an on-demand data sync."""
    result = await cache_service.sync()
    return SyncResult(**result)
