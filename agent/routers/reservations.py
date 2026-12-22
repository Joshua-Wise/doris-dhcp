import logging

from fastapi import APIRouter, HTTPException

from ..models import Reservation, ReservationCreate
from ..services.cache import cache_service
from ..services.dhcp import dhcp_service, PowerShellError
from ._replication import replicate_to_partner

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reservations", tags=["reservations"])


@router.get("", response_model=list[Reservation])
async def list_all_reservations():
    """List all reservations across all scopes."""
    data = await cache_service.get_all_reservations()
    return [Reservation.model_validate(d) for d in data]


@router.post("", response_model=Reservation, status_code=201)
async def create_reservation(body: ReservationCreate):
    """Create a new DHCP reservation."""
    try:
        result = await dhcp_service.add_reservation(
            scope_id=body.scope_id,
            ip_address=body.ip_address,
            client_id=body.client_id,
            name=body.name,
            description=body.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PowerShellError as exc:
        logger.error("Failed to create reservation: %s", exc.stderr)
        raise HTTPException(status_code=500, detail=exc.stderr or str(exc))

    # Refresh cache for this scope — leases too, since converting a lease
    # to a reservation changes its AddressState
    await cache_service.refresh_reservations(body.scope_id)
    await cache_service.refresh_leases(body.scope_id)
    await replicate_to_partner(body.scope_id)

    return Reservation.model_validate(result)


@router.delete("/{scope_id}/{ip_address}", status_code=204)
async def delete_reservation(scope_id: str, ip_address: str):
    """Delete a DHCP reservation."""
    try:
        await dhcp_service.remove_reservation(scope_id, ip_address)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PowerShellError as exc:
        logger.error("Failed to delete reservation: %s", exc.stderr)
        raise HTTPException(status_code=500, detail=exc.stderr or str(exc))

    # Refresh cache for this scope
    await cache_service.refresh_reservations(scope_id)
    await replicate_to_partner(scope_id)
