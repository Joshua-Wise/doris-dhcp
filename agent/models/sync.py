from pydantic import BaseModel
from typing import Optional


class SyncStatus(BaseModel):
    last_sync: Optional[str] = None
    # Time the incremental event path last applied a change
    last_event: Optional[str] = None
    # Monotonic counter bumped on every cache write (full sync, event
    # batch, stats refresh, write-endpoint refresh). The UI refetches
    # when it changes.
    data_version: int = 0
    syncing: bool = False
    # Audit-log tailer: running | disabled | error | unsupported
    tailer_state: str = "disabled"
    tailer_detail: Optional[str] = None


class SyncResult(BaseModel):
    status: str
    scopes: Optional[int] = None
    leases: Optional[int] = None
    reservations: Optional[int] = None
    synced_at: Optional[str] = None
