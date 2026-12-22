import re
from typing import Optional

_MAC_HEX_RE = re.compile(r"[^0-9a-fA-F]")


def normalize_mac(raw: Optional[str]) -> Optional[str]:
    """Canonical 12-char lowercase hex form of a MAC, or None if not one.

    Windows DHCP ClientIds sometimes carry a leading hardware-type byte
    (7 bytes instead of 6) — strip it. Non-MAC ClientIds (BOOTP strings,
    DUIDs) return None so callers can skip them.
    """
    if not raw:
        return None
    hexstr = _MAC_HEX_RE.sub("", raw).lower()
    if len(hexstr) == 14:
        hexstr = hexstr[2:]
    return hexstr if len(hexstr) == 12 else None


def format_mac(mac_hex: str) -> str:
    """Dashed display form (aa-bb-cc-dd-ee-ff) of a normalized MAC."""
    return "-".join(mac_hex[i:i + 2] for i in range(0, 12, 2))


def get_memory_mb() -> Optional[float]:
    """Current process RSS in MB, or None if psutil is unavailable."""
    try:
        import psutil
    except ImportError:
        return None
    try:
        return round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
    except Exception:
        return None
