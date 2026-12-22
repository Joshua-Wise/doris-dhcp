import re

from fastapi import APIRouter, HTTPException

from ..models import IpHistoryEntry, IpInfo, Lease, Reservation
from ..services.cache import cache_service
from ..utils import format_mac

router = APIRouter(prefix="/ips", tags=["ips"])

_IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


@router.get("/{ip}", response_model=IpInfo)
async def get_ip(ip: str):
    """Current holder(s) and tenancy history of an IP address."""
    if not _IP_RE.match(ip):
        raise HTTPException(status_code=400, detail=f"Not an IPv4 address: {ip}")
    leases = await cache_service.get_ip_leases(ip)
    reservations = await cache_service.get_ip_reservations(ip)
    history = await cache_service.get_ip_history(ip)
    return IpInfo(
        ip=ip,
        leases=[Lease(**row) for row in leases],
        reservations=[Reservation(**row) for row in reservations],
        history=[
            IpHistoryEntry(**{**row, "mac": format_mac(row["mac"])})
            for row in history
        ],
    )
