from pydantic import BaseModel, Field
from typing import Optional


class ScopeStatistics(BaseModel):
    """Utilization statistics for a DHCP scope."""

    scope_id: str = Field(..., alias="ScopeId")
    addresses_free: int = Field(..., alias="AddressesFree")
    addresses_in_use: int = Field(..., alias="AddressesInUse")
    reserved_address: int = Field(..., alias="ReservedAddress")
    pending_offers: int = Field(..., alias="PendingOffers")
    percentage_in_use: float = Field(..., alias="PercentageInUse")

    model_config = {"populate_by_name": True}


class Scope(BaseModel):
    """DHCP v4 Scope configuration."""

    scope_id: str = Field(..., alias="ScopeId")
    name: str = Field(..., alias="Name")
    description: Optional[str] = Field(None, alias="Description")
    subnet_mask: str = Field(..., alias="SubnetMask")
    start_range: str = Field(..., alias="StartRange")
    end_range: str = Field(..., alias="EndRange")
    state: str = Field(..., alias="State")
    lease_duration: Optional[str] = Field(None, alias="LeaseDuration")
    type: Optional[str] = Field(None, alias="Type")
    superscope_name: Optional[str] = Field(None, alias="SuperscopeName")

    model_config = {"populate_by_name": True}


class ScopeWithStats(Scope):
    """Scope with embedded utilization statistics."""

    statistics: Optional[ScopeStatistics] = None


class ScopeStateUpdate(BaseModel):
    """Request body for activating/deactivating a scope."""

    state: str
