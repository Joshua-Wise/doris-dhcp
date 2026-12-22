from fastapi import APIRouter, Query

from ..services.cache import cache_service

router = APIRouter(prefix="/search", tags=["search"])


@router.get("")
async def global_search(
    q: str = Query(..., min_length=2, description="Search across scopes, leases, and reservations"),
):
    """Search across all data types."""
    return await cache_service.global_search(q)
