from fastapi import APIRouter, Query

from ..config import settings
from ..models.history import UtilizationSnapshot, AlertThresholds
from ..services.cache import cache_service

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=list[UtilizationSnapshot])
async def get_utilization_history(
    hours: int = Query(168, ge=1, le=8760, description="Hours of history to return"),
):
    """Get historical utilization snapshots."""
    data = await cache_service.get_utilization_history(hours)
    return [UtilizationSnapshot(**d) for d in data]


@router.get("/thresholds", response_model=AlertThresholds)
async def get_alert_thresholds():
    """Get configured alert thresholds."""
    return AlertThresholds(
        warning=settings.alert_warning_threshold,
        critical=settings.alert_critical_threshold,
    )
