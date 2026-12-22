from pydantic import BaseModel
from typing import Optional


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    dhcp_server: str
    server_name: Optional[str] = None
    memory_mb: Optional[float] = None
