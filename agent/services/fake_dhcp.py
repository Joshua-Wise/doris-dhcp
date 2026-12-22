"""Fake DHCP backend for developing off-Windows.

Activated with DORIS_FAKE_DHCP=1 (see dhcp.py). Serves canned
scopes/reservations/options, and derives current lease state from the
same audit-log file the tailer reads (point DORIS_AUDIT_LOG_PATH at
a .log file) — an appended Assign line becomes a lease the fake server
"has", a Release line removes it, so the full incremental pipeline
(tailer → parser → targeted fetch → cache → UI) runs for real.

Replay helper to generate live events:

    DORIS_AUDIT_LOG_PATH=/tmp/DhcpSrvLog-Replay.log \
        python -m agent.services.fake_dhcp --interval 5
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..config import settings
from .audit_parser import parse_line
from .dhcp import DHCPService

_SCOPES = [
    {
        "ScopeId": "10.20.30.0", "Name": "Office", "Description": "Fake office scope",
        "SubnetMask": "255.255.255.0", "StartRange": "10.20.30.10",
        "EndRange": "10.20.30.250", "State": "Active",
        "LeaseDuration": "8.00:00:00", "Type": "Dhcp", "SuperscopeName": None,
    },
    {
        "ScopeId": "10.20.32.0", "Name": "Lab", "Description": "Fake lab scope",
        "SubnetMask": "255.255.255.0", "StartRange": "10.20.32.10",
        "EndRange": "10.20.32.250", "State": "Active",
        "LeaseDuration": "8.00:00:00", "Type": "Dhcp", "SuperscopeName": None,
    },
]

_RESERVATIONS = [
    {
        "IPAddress": "10.20.30.5", "ScopeId": "10.20.30.0",
        "ClientId": "00-11-22-33-44-55", "Name": "printer-office",
        "Description": "Front desk printer", "Type": "Dhcp", "AddressState": "ActiveReservation",
    },
]

_OPTIONS = {
    "10.20.30.0": [
        {"OptionId": 3, "Name": "Router", "Value": "10.20.30.1", "Type": "IPv4Address"},
        {"OptionId": 6, "Name": "DNS Servers", "Value": "10.20.0.10, 10.20.0.11", "Type": "IPv4Address"},
    ],
    "10.20.32.0": [
        {"OptionId": 3, "Name": "Router", "Value": "10.20.32.1", "Type": "IPv4Address"},
    ],
}

_SEED_LEASES = [
    {
        "IPAddress": "10.20.30.11", "ScopeId": "10.20.30.0",
        "ClientId": "aa-bb-cc-00-00-01", "HostName": "seed-laptop.local",
        "AddressState": "Active", "ClientType": "Dhcp", "Description": None,
        "DnsRR": "A", "DnsRegistration": "Complete", "ServerIP": "10.20.30.2",
    },
]

# Assign/renew events create or refresh a lease; release, conflict,
# delete, and expiry remove it.
_ADD_IDS = {10, 11, 20, 21}
_REMOVE_IDS = {12, 13, 16, 17, 18, 23}


def _scope_for_ip(ip: str) -> str | None:
    prefix = ip.rsplit(".", 1)[0]
    for scope in _SCOPES:
        if scope["ScopeId"].startswith(prefix + "."):
            return scope["ScopeId"]
    return None


def _format_mac(mac_raw: str | None) -> str:
    if not mac_raw:
        return "00-00-00-00-00-00"
    raw = mac_raw.replace("-", "").replace(":", "").lower()
    return "-".join(raw[i:i + 2] for i in range(0, len(raw), 2))


class FakeDHCPService(DHCPService):
    async def _run_ps(self, command, semaphore=None):
        raise RuntimeError(
            f"Fake DHCP mode must not spawn PowerShell (command: {command[:60]}...)"
        )

    @staticmethod
    def _log_path() -> Path | None:
        return Path(settings.audit_log_path) if settings.audit_log_path else None

    def _current_leases(self) -> dict[str, dict]:
        """Replay the audit log into lease state, on top of the seeds."""
        leases = {l["IPAddress"]: dict(l) for l in _SEED_LEASES}
        expiry = (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat()
        for lease in leases.values():
            lease["LeaseExpiryTime"] = expiry

        path = self._log_path()
        if not path or not path.exists():
            return leases
        for line in path.read_text(encoding="cp1252").splitlines():
            event = parse_line(line)
            if not event or not event.ip:
                continue
            scope = _scope_for_ip(event.ip)
            if event.event_id in _ADD_IDS and scope:
                leases[event.ip] = {
                    "IPAddress": event.ip,
                    "ScopeId": scope,
                    "ClientId": _format_mac(event.mac_raw),
                    "HostName": event.hostname,
                    "AddressState": "Active",
                    "LeaseExpiryTime": expiry,
                    "ClientType": "Dhcp",
                    "Description": None,
                    "DnsRR": None,
                    "DnsRegistration": None,
                    "ServerIP": "10.20.30.2",
                }
            elif event.event_id in _REMOVE_IDS:
                leases.pop(event.ip, None)
        return leases

    async def get_scopes(self):
        return [dict(s) for s in _SCOPES]

    async def get_scope_statistics(self):
        leases = self._current_leases()
        stats = []
        for scope in _SCOPES:
            in_use = sum(
                1 for l in leases.values() if l["ScopeId"] == scope["ScopeId"]
            )
            stats.append({
                "ScopeId": scope["ScopeId"],
                "AddressesFree": 240 - in_use,
                "AddressesInUse": in_use,
                "ReservedAddress": 1 if scope["ScopeId"] == "10.20.30.0" else 0,
                "PendingOffers": 0,
                "PercentageInUse": round(in_use / 240 * 100, 1),
            })
        return stats

    async def get_leases(self, scope_id):
        return [
            dict(l) for l in self._current_leases().values()
            if l["ScopeId"] == scope_id
        ]

    async def get_leases_by_ips(self, ips):
        leases = self._current_leases()
        return [dict(leases[ip]) for ip in ips if ip in leases]

    async def get_reservations(self, scope_id):
        return [dict(r) for r in _RESERVATIONS if r["ScopeId"] == scope_id]

    async def get_scope_options(self, scope_id):
        return [dict(o) for o in _OPTIONS.get(scope_id, [])]

    async def get_audit_log_settings(self):
        path = self._log_path()
        return {
            "Path": str(path.parent) if path else "",
            "Enable": True,
            "MaxMBFileSize": 70,
        }

    async def enable_audit_log(self):
        pass

    async def check_health(self):
        return True

    async def add_reservation(self, scope_id, ip_address, client_id, name="", description=""):
        raise RuntimeError("Writes are not supported in fake DHCP mode")

    async def remove_reservation(self, scope_id, ip_address):
        raise RuntimeError("Writes are not supported in fake DHCP mode")

    async def remove_lease(self, scope_id, ip_address):
        raise RuntimeError("Writes are not supported in fake DHCP mode")

    async def set_scope_state(self, scope_id, state):
        raise RuntimeError("Writes are not supported in fake DHCP mode")


_PREAMBLE = (
    "\t\tMicrosoft DHCP Service Activity Log\n\n"
    "ID,Date,Time,Description,IP Address,Host Name,MAC Address,User Name,"
    " TransactionID, QResult,Probationtime, CorrelationID,Dhcid,"
    "VendorClass(Hex),VendorClass(ASCII),UserClass(Hex),UserClass(ASCII),"
    "RelayAgentInformation,DnsRegError.\n"
)

# (event_id, description, ip, hostname, mac) — cycled forever
_REPLAY_SCRIPT = [
    (10, "Assign", "10.20.30.42", "replay-laptop.local", "AABBCC000042"),
    (10, "Assign", "10.20.32.17", "replay-sensor.local", "AABBCC000017"),
    (11, "Renew", "10.20.30.42", "replay-laptop.local", "AABBCC000042"),
    (10, "Assign", "10.20.30.77", "replay-phone.local", "AABBCC000077"),
    (12, "Release", "10.20.30.42", "replay-laptop.local", "AABBCC000042"),
    (11, "Renew", "10.20.32.17", "replay-sensor.local", "AABBCC000017"),
    (12, "Release", "10.20.30.77", "replay-phone.local", "AABBCC000077"),
    (12, "Release", "10.20.32.17", "replay-sensor.local", "AABBCC000017"),
]


def _replay(interval: float) -> None:
    path = Path(settings.audit_log_path)
    if not path.suffix == ".log":
        raise SystemExit("Set DORIS_AUDIT_LOG_PATH to a .log file for replay")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_PREAMBLE, encoding="cp1252")
        print(f"Created {path}")
    step = 0
    while True:
        eid, desc, ip, host, mac = _REPLAY_SCRIPT[step % len(_REPLAY_SCRIPT)]
        stamp = datetime.now().strftime("%m/%d/%y,%H:%M:%S")
        line = f"{eid},{stamp},{desc},{ip},{host},{mac},,1,0,,,,,,,,,0\n"
        with path.open("a", encoding="cp1252") as f:
            f.write(line)
        print(f"appended: {line.strip()}")
        step += 1
        time.sleep(interval)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Append fake DHCP audit events")
    parser.add_argument("--interval", type=float, default=5.0)
    args = parser.parse_args()
    _replay(args.interval)
