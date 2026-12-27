import csv
import io
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from ..models import ScopeWithStats, Lease, Reservation, ScopeStateUpdate
from ..services.cache import cache_service
from ..services.dhcp import dhcp_service, PowerShellError
from ._admin import require_admin
from ._replication import replicate_to_partner

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scopes", tags=["scopes"])


@router.get("", response_model=list[ScopeWithStats])
async def list_scopes(
    min_utilization: float | None = Query(
        None, ge=0, le=100,
        description="Only scopes at or above this percentage in use",
    ),
):
    """List all DHCP scopes with utilization statistics."""
    data = await cache_service.get_scopes_with_stats()
    if min_utilization is not None:
        data = [
            s for s in data
            if s["statistics"]
            and s["statistics"]["PercentageInUse"] >= min_utilization
        ]
    return [ScopeWithStats.model_validate(s) for s in data]


@router.get("/export/csv")
async def export_scopes_csv():
    """Export all scopes as CSV."""
    data = await cache_service.get_scopes_with_stats()
    output = io.StringIO()
    fields = [
        "ScopeId", "Name", "Description", "SubnetMask", "StartRange",
        "EndRange", "State", "LeaseDuration", "AddressesInUse",
        "AddressesFree", "ReservedAddress", "PercentageInUse",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for scope in data:
        flat = {**scope}
        stats = flat.pop("statistics", None) or {}
        flat.update(stats)
        writer.writerow(flat)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=scopes.csv"},
    )


@router.get("/{scope_id}", response_model=ScopeWithStats)
async def get_scope(scope_id: str):
    """One scope with its utilization statistics."""
    scope = await cache_service.get_scope_with_stats(scope_id)
    if scope is None:
        raise HTTPException(status_code=404, detail="Scope not found")
    return ScopeWithStats.model_validate(scope)


@router.post(
    "/{scope_id}/state", status_code=204, dependencies=[Depends(require_admin)]
)
async def set_scope_state(scope_id: str, body: ScopeStateUpdate):
    """Activate or deactivate a scope (direct PowerShell). Admins only."""
    try:
        await dhcp_service.set_scope_state(scope_id, body.state)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PowerShellError as exc:
        logger.error("Failed to set scope state: %s", exc.stderr)
        raise HTTPException(status_code=500, detail=exc.stderr or str(exc))

    # Refresh cached scope data so the new state is visible immediately
    await cache_service.refresh_scopes()
    await replicate_to_partner(scope_id)


@router.get("/{scope_id}/options")
async def list_scope_options(scope_id: str):
    """List DHCP option values for a scope."""
    return await cache_service.get_scope_options(scope_id)


@router.get("/{scope_id}/leases", response_model=list[Lease])
async def list_leases(scope_id: str):
    """List active leases for a scope."""
    data = await cache_service.get_leases(scope_id)
    return [Lease.model_validate(d) for d in data]


@router.get("/{scope_id}/reservations", response_model=list[Reservation])
async def list_reservations(scope_id: str):
    """List reservations for a scope."""
    data = await cache_service.get_reservations(scope_id)
    return [Reservation.model_validate(d) for d in data]
