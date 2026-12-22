from pydantic import BaseModel


class UtilizationSnapshot(BaseModel):
    timestamp: str
    ScopeId: str
    AddressesInUse: int
    AddressesFree: int
    PercentageInUse: float


class AlertThresholds(BaseModel):
    warning: int
    critical: int
