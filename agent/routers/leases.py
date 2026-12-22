import csv
import io
import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from ..models import Lease
from ..services.cache import cache_service
from ..services.dhcp import dhcp_service, PowerShellError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/leases", tags=["leases"])


@router.get("", response_model=list[Lease])
async def list_all_leases():
    """List all leases across all scopes."""
    data = await cache_service.get_all_leases()
    return [Lease.model_validate(d) for d in data]


@router.get("/export/csv")
async def export_leases_csv():
    """Export all leases as CSV."""
    data = await cache_service.get_all_leases()
    output = io.StringIO()
    fields = [
        "IPAddress", "ScopeId", "ClientId", "HostName", "AddressState",
        "LeaseExpiryTime", "ClientType", "Description",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(data)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=leases.csv"},
    )


@router.get("/search", response_model=list[Lease])
async def search_leases(
    q: str | None = Query(
        None, min_length=2, description="Search by IP, MAC, or hostname"
    ),
    hostname: str | None = Query(
        None, min_length=1, description="Exact hostname match (case-insensitive)"
    ),
):
    """Search leases across all scopes."""
    if hostname is not None:
        data = await cache_service.get_leases_by_hostname(hostname)
    elif q is not None:
        data = await cache_service.search_leases(q)
    else:
        raise HTTPException(status_code=422, detail="Provide q or hostname")
    return [Lease.model_validate(d) for d in data]


@router.delete("/{scope_id}/{ip_address}", status_code=204)
async def release_lease(scope_id: str, ip_address: str):
    """Release (delete) a DHCP lease (direct PowerShell)."""
    try:
        await dhcp_service.remove_lease(scope_id, ip_address)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PowerShellError as exc:
        logger.error("Failed to release lease: %s", exc.stderr)
        raise HTTPException(status_code=500, detail=exc.stderr or str(exc))

    # Refresh cache for this scope
    await cache_service.refresh_leases(scope_id)
