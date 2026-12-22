from pydantic import BaseModel, Field
from typing import Optional

from .lease import Lease
from .reservation import Reservation


class DeviceHistoryEntry(BaseModel):
    """One continuous interval during which a device held an IP."""

    ip_address: str = Field(..., alias="IPAddress")
    scope_id: str = Field(..., alias="ScopeId")
    host_name: Optional[str] = Field(None, alias="HostName")
    first_seen: str
    last_seen: str

    model_config = {"populate_by_name": True}


class Device(BaseModel):
    """Everything known about a device, keyed by MAC address."""

    mac: str
    vendor: Optional[str] = None
    hostnames: list[str] = []
    leases: list[Lease] = []
    reservations: list[Reservation] = []


class IpHistoryEntry(BaseModel):
    """One continuous interval during which a device held this IP."""

    mac: str
    host_name: Optional[str] = Field(None, alias="HostName")
    scope_id: str = Field(..., alias="ScopeId")
    first_seen: str
    last_seen: str

    model_config = {"populate_by_name": True}


class IpInfo(BaseModel):
    """Current state and tenancy history of a single IP address."""

    ip: str
    leases: list[Lease] = []
    reservations: list[Reservation] = []
    history: list[IpHistoryEntry] = []
