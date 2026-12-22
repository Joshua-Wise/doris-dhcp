import logging
import re
from typing import Optional

from fastapi import APIRouter, Query
from mac_vendor_lookup import AsyncMacLookup, InvalidMacError, VendorNotFoundError

from ..config import CONFIG_DIR

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/oui", tags=["oui"])

# Keep the downloaded vendor DB next to the rest of our state; the default
# (~/.cache) lands in the SYSTEM profile when running as a Windows service.
_OUI_CACHE = CONFIG_DIR / "oui-cache" / "mac-vendors.txt"
AsyncMacLookup.cache_path = str(_OUI_CACHE)

_mac_lookup = AsyncMacLookup()
_loaded = False

# Windows DHCP ClientId often has a hardware-type prefix byte (e.g. "01-")
# that makes it 7 bytes instead of 6. Strip it before lookup.
_SEP_RE = re.compile(r"[-:.]")


def _normalize_mac(raw: str) -> str:
    parts = _SEP_RE.split(raw.strip())
    # 7 parts means a leading hardware-type byte — drop it
    if len(parts) == 7:
        parts = parts[1:]
    return ":".join(parts)


def _is_locally_administered(mac: str) -> bool:
    """Check if MAC is locally administered (no OUI registration)."""
    first_octet = mac.split(":")[0]
    try:
        return int(first_octet, 16) & 0x02 != 0
    except (ValueError, IndexError):
        return False


async def vendor_for(mac: str) -> Optional[str]:
    """Vendor name for a MAC in any common format, or None.

    Loads the OUI database on first use; every failure mode (bad MAC,
    unknown OUI, download failure) degrades to None.
    """
    global _loaded
    normalized = _normalize_mac(mac)

    if _is_locally_administered(normalized):
        return "Locally administered"

    try:
        if not _loaded:
            _OUI_CACHE.parent.mkdir(parents=True, exist_ok=True)
            await _mac_lookup.load_vendors()
            _loaded = True
        return await _mac_lookup.lookup(normalized)
    except (InvalidMacError, VendorNotFoundError):
        return None
    except Exception:
        logger.exception("OUI lookup failed for %s (normalized: %s)", mac, normalized)
        return None


@router.get("")
async def lookup_mac(
    mac: str = Query(..., min_length=6, description="MAC address to look up"),
):
    """Look up the vendor/manufacturer for a MAC address."""
    return {"mac": mac, "vendor": await vendor_for(mac)}
