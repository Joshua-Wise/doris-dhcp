from pydantic import BaseModel, Field
from typing import Optional


class Reservation(BaseModel):
    """DHCP v4 Reservation."""

    ip_address: str = Field(..., alias="IPAddress")
    scope_id: str = Field(..., alias="ScopeId")
    client_id: str = Field(..., alias="ClientId")
    name: Optional[str] = Field(None, alias="Name")
    description: Optional[str] = Field(None, alias="Description")
    type: Optional[str] = Field(None, alias="Type")
    address_state: Optional[str] = Field(None, alias="AddressState")

    model_config = {"populate_by_name": True}


class ReservationCreate(BaseModel):
    """Request body for creating a DHCP reservation."""

    scope_id: str
    ip_address: str
    client_id: str
    name: str = ""
    description: str = ""
