from pydantic import BaseModel, Field
from typing import Optional


class Lease(BaseModel):
    """DHCP v4 Lease record."""

    ip_address: str = Field(..., alias="IPAddress")
    scope_id: str = Field(..., alias="ScopeId")
    client_id: str = Field(..., alias="ClientId")
    host_name: Optional[str] = Field(None, alias="HostName")
    address_state: str = Field(..., alias="AddressState")
    lease_expiry_time: Optional[str] = Field(None, alias="LeaseExpiryTime")
    client_type: Optional[str] = Field(None, alias="ClientType")
    description: Optional[str] = Field(None, alias="Description")
    dns_rr: Optional[str] = Field(None, alias="DnsRR")
    dns_registration: Optional[str] = Field(None, alias="DnsRegistration")
    server_ip: Optional[str] = Field(None, alias="ServerIP")

    model_config = {"populate_by_name": True}
