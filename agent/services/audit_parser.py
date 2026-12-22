"""Parser for Windows DHCP Server audit log lines.

Pure functions, no I/O — the tailer feeds lines in, LeaseEvents come
out. The log (DhcpSrvLog-<Day>.log) is CSV-ish with a prose preamble,
an event-ID legend, and a header row; data lines look like:

    10,08/11/26,07:32:15,Assign,10.20.30.40,HOST.example.com,AABBCCDDEEFF,,...

Column layout varies slightly across Windows Server versions (newer
ones append columns), so only the stable leading columns are used, and
the IP column is re-located defensively if a description ever contains
a comma.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from typing import Optional

# Event IDs that change lease state on the server, worth a targeted
# refresh of the affected IP: assign, renew, release, conflict/declined,
# deleted, expired (DNS variants), BOOTP assigns and delete. The IDs are
# documented in the log's own preamble; DNS updates (30-36), service
# lifecycle (00-03), cleanup (24/25), NACK/exhausted (14/15/22), and
# rogue detection (50+) don't move lease state for a specific client IP.
LEASE_AFFECTING_IDS = frozenset({10, 11, 12, 13, 16, 17, 18, 20, 21, 23})

# Events that positively tie a MAC to an IP at a moment in time — fed to
# device history with the log line's own timestamp.
HISTORY_IDS = frozenset({10, 11, 20, 21})

_IP_RE = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")
_ID_RE = re.compile(r"^\d{2}$")

# ID, Date, Time, Description, IP, HostName, MAC is the stable prefix
# across server versions.
_MIN_FIELDS = 7


@dataclass(frozen=True)
class LeaseEvent:
    event_id: int
    timestamp_utc: str  # ISO 8601, UTC
    ip: Optional[str]
    hostname: Optional[str]
    mac_raw: Optional[str]
    description: str

    @property
    def lease_affecting(self) -> bool:
        return self.event_id in LEASE_AFFECTING_IDS and self.ip is not None

    @property
    def history_relevant(self) -> bool:
        return (
            self.event_id in HISTORY_IDS
            and self.ip is not None
            and self.mac_raw is not None
        )


def parse_line(line: str, tz: Optional[tzinfo] = None) -> Optional[LeaseEvent]:
    """Parse one audit-log line; None for preamble, header, blank, or
    malformed lines.

    tz is the timezone the DHCP server writes local timestamps in;
    None uses the system local timezone (correct when the agent runs on
    the DHCP server itself, as it normally does).
    """
    line = line.strip()
    if not line:
        return None

    fields = line.split(",")
    if len(fields) < _MIN_FIELDS:
        return None
    if not _ID_RE.match(fields[0]):
        return None  # header row ("ID,...") or stray preamble text

    try:
        event_id = int(fields[0])
        naive = datetime.strptime(
            f"{fields[1]} {fields[2]}", "%m/%d/%y %H:%M:%S"
        )
    except ValueError:
        return None

    localized = naive.replace(tzinfo=tz) if tz else naive.astimezone()
    timestamp_utc = localized.astimezone(timezone.utc).isoformat()

    # Stable positions: Description=3, IP=4, HostName=5, MAC=6. If the
    # description contained a comma the IP shifts right — re-locate it.
    ip_index = 4
    if fields[4] and not _IP_RE.match(fields[4]):
        ip_index = next(
            (
                i
                for i in range(4, min(len(fields) - 2, 8))
                if _IP_RE.match(fields[i])
            ),
            4,
        )

    description = ",".join(fields[3:ip_index]) if ip_index > 4 else fields[3]
    ip = fields[ip_index] if _IP_RE.match(fields[ip_index]) else None
    hostname = fields[ip_index + 1].strip() or None
    mac_raw = fields[ip_index + 2].strip() or None

    return LeaseEvent(
        event_id=event_id,
        timestamp_utc=timestamp_utc,
        ip=ip,
        hostname=hostname,
        mac_raw=mac_raw,
        description=description,
    )
