import socket

from fastapi import APIRouter

from ..config import settings
from ..models import HealthResponse
from ..services.dhcp import dhcp_service
from ..utils import get_memory_mb

VERSION = "0.9.0"


def _get_server_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return socket.gethostname()


_server_name = settings.server_name or _get_server_ip()

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Check agent and DHCP server health."""
    dhcp_ok = await dhcp_service.check_health()
    return HealthResponse(
        status="ok" if dhcp_ok else "degraded",
        version=VERSION,
        dhcp_server="reachable" if dhcp_ok else "unreachable",
        server_name=_server_name,
        memory_mb=get_memory_mb(),
    )
