import logging

from fastapi import HTTPException

from ..services.dhcp import dhcp_service, PowerShellError

logger = logging.getLogger(__name__)


async def replicate_to_partner(scope_id: str) -> None:
    """Copy a scope's configuration change to its failover partner.

    Call after a successful write and cache refresh. If replication
    fails the change is still saved on this server, so the 502 says
    exactly that and points at the manual fix.
    """
    try:
        await dhcp_service.replicate_scope(scope_id)
    except PowerShellError as exc:
        logger.error("Failover replication failed for scope %s: %s", scope_id, exc.stderr)
        raise HTTPException(
            status_code=502,
            detail=(
                f"Saved on this server, but replicating scope {scope_id} to its "
                f"failover partner failed: {exc.stderr or exc}. Run Replicate Scope "
                f"in the DHCP console to sync the partner."
            ),
        )
