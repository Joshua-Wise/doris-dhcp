from fastapi import APIRouter, HTTPException

from ..models import Device, DeviceHistoryEntry, Lease, Reservation
from ..services.cache import cache_service
from ..utils import format_mac, normalize_mac
from .oui import vendor_for

router = APIRouter(prefix="/devices", tags=["devices"])


def _canonical(mac: str) -> str:
    norm = normalize_mac(mac)
    if not norm:
        raise HTTPException(status_code=400, detail=f"Not a MAC address: {mac}")
    return norm


@router.get("/{mac}", response_model=Device)
async def get_device(mac: str):
    """Everything known about a device: leases, reservations, vendor."""
    norm = _canonical(mac)
    display = format_mac(norm)
    leases = await cache_service.get_device_leases(norm)
    reservations = await cache_service.get_device_reservations(norm)
    hostnames = await cache_service.get_device_hostnames(norm)
    return Device(
        mac=display,
        vendor=await vendor_for(display),
        hostnames=hostnames,
        leases=[Lease(**row) for row in leases],
        reservations=[Reservation(**row) for row in reservations],
    )


@router.get("/{mac}/history", response_model=list[DeviceHistoryEntry])
async def get_device_history(mac: str):
    """IP tenancy intervals recorded for this MAC, newest first."""
    norm = _canonical(mac)
    rows = await cache_service.get_device_history(norm)
    return [DeviceHistoryEntry(**row) for row in rows]
