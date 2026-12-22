import asyncio
import json
import logging
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from typing import Union

from ..config import settings

logger = logging.getLogger(__name__)

# PowerShell field lists for Select-Object.
# Using Select-Object converts rich .NET types (like [IPAddress]) into plain
# strings, which avoids broken nested JSON from ConvertTo-Json.
_SCOPE_FIELDS = (
    "ScopeId,Name,Description,SubnetMask,StartRange,EndRange,"
    "State,LeaseDuration,Type,SuperscopeName"
)
_STATS_FIELDS = (
    "ScopeId,AddressesFree,AddressesInUse,ReservedAddress,"
    "PendingOffers,PercentageInUse"
)
_LEASE_FIELDS = (
    "IPAddress,ScopeId,ClientId,HostName,AddressState,"
    "LeaseExpiryTime,ClientType,Description,DnsRR,DnsRegistration,ServerIP"
)
_RESERVATION_FIELDS = (
    "IPAddress,ScopeId,ClientId,Name,Description,Type,AddressState"
)
_OPTION_FIELDS = "OptionId,Name,Value,Type"

# Fields that may come back as .NET IPAddress objects (dicts) instead of strings.
_IP_FIELDS = {"ScopeId", "IPAddress", "SubnetMask", "StartRange", "EndRange", "ServerIP"}

_IP_PATTERN = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")
_MAC_PATTERN = re.compile(r"^([0-9a-fA-F]{2}[-:]){5}[0-9a-fA-F]{2}$")
_WCFDATE_RE = re.compile(r"/Date\((\d+)\)/")

# Below-normal priority for powershell.exe children so bulk JSON dumps
# never contend with the DHCP service itself. 0 (no-op) off Windows.
_PS_CREATIONFLAGS = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)

# Per-IP lease-lookup errors matching these are infrastructure failures
# (retry-worthy), not "this IP has no lease". Categories are PowerShell
# ErrorCategory names, hints are substring-matched against the error's
# FullyQualifiedErrorId + message, all lowercase.
_LOOKUP_INFRA_CATEGORIES = {
    "connectionerror",
    "resourceunavailable",
    "securityerror",
    "authenticationerror",
    "permissiondenied",
    "notinstalled",
}
_LOOKUP_INFRA_HINTS = (
    "commandnotfound",
    "rpc",
    "unavailable",
    "denied",
    "timed out",
    "timeout",
    "cannot connect",
    "unreachable",
)


def _normalize_datetime(value: object) -> Union[str, None]:
    """Convert PowerShell DateTime to ISO 8601 string.

    PowerShell 5.1 serializes DateTime as "/Date(1234567890000)/".
    PowerShell 7 uses ISO 8601 natively. This handles both.
    """
    if value is None:
        return None
    if isinstance(value, str):
        match = _WCFDATE_RE.search(value)
        if match:
            timestamp_ms = int(match.group(1))
            dt = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
            return dt.isoformat()
        return value
    if isinstance(value, dict) and "DateTime" in value:
        return value["DateTime"]
    return str(value)


def _normalize_timespan(value: object) -> Union[str, None]:
    """Convert PowerShell TimeSpan to 'd.HH:MM:SS' string.

    At ConvertTo-Json -Depth 4, TimeSpan becomes a dict with
    Days, Hours, Minutes, Seconds fields.
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        days = value.get("Days", 0)
        hours = value.get("Hours", 0)
        minutes = value.get("Minutes", 0)
        seconds = value.get("Seconds", 0)
        return f"{days}.{hours:02d}:{minutes:02d}:{seconds:02d}"
    return str(value)


def _normalize_ip_fields(record: dict) -> dict:
    """Convert .NET IPAddress objects (serialized as dicts) to plain strings.

    PowerShell's ConvertTo-Json at depth 4 can serialize IPAddress objects
    as dicts with keys like 'AddressFamily', 'Address', 'IPAddressToString', etc.
    """
    for key in _IP_FIELDS:
        val = record.get(key)
        if isinstance(val, dict):
            record[key] = val.get("IPAddressToString", str(val))
    return record


class PowerShellError(Exception):
    """Raised when a PowerShell command fails."""

    def __init__(self, message: str, stderr: str = ""):
        self.stderr = stderr
        super().__init__(message)


class DHCPService:
    """Interface to Windows DHCP Server via PowerShell cmdlets."""

    def __init__(self):
        self._semaphore = asyncio.Semaphore(5)
        self._health_semaphore = asyncio.Semaphore(1)
        self._health_lock = asyncio.Lock()
        self._health_cached: Union[bool, None] = None
        self._health_cache_time = 0.0

    async def _run_ps(
        self,
        command: str,
        semaphore: Union[asyncio.Semaphore, None] = None,
    ) -> list[dict]:
        """Execute a PowerShell command and return parsed JSON.

        Wraps the command with ConvertTo-Json, runs it via subprocess,
        and returns the parsed result as a list of dicts. Concurrency is
        bounded by the shared semaphore unless a dedicated one is given.
        """
        full_command = f"{command} | ConvertTo-Json -Depth 4 -Compress"

        async with semaphore if semaphore is not None else self._semaphore:
            process = await asyncio.create_subprocess_exec(
                settings.powershell_path,
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                full_command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                creationflags=_PS_CREATIONFLAGS,
            )

            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=settings.powershell_timeout,
                )
            except asyncio.TimeoutError:
                # Kill and reap the process. Calling communicate() a second
                # time after cancellation can leave pipe readers and the
                # process handle alive, leaking memory on long-running agents.
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()
                raise PowerShellError(
                    f"PowerShell command timed out after {settings.powershell_timeout}s"
                )

        if process.returncode != 0:
            error_msg = stderr.decode("utf-8", errors="replace").strip()
            logger.error(
                "PowerShell error (rc=%d): %s", process.returncode, error_msg
            )
            raise PowerShellError(
                f"PowerShell command failed (rc={process.returncode})",
                stderr=error_msg,
            )

        output = stdout.decode("utf-8", errors="replace").strip()

        if not output:
            return []

        parsed = json.loads(output)

        # ConvertTo-Json returns a single object (not an array) when there
        # is exactly one result, and can emit a bare "null" for empty
        # input. Normalize to always return a list.
        if parsed is None:
            return []
        if isinstance(parsed, dict):
            parsed = [parsed]

        return [_normalize_ip_fields(record) for record in parsed]

    @staticmethod
    def _validate_ip(value: str) -> None:
        """Validate that a string looks like an IPv4 address.

        Prevents PowerShell command injection via scope_id parameters.
        """
        if not _IP_PATTERN.match(value):
            raise ValueError(f"Invalid IP address format: {value}")

    @staticmethod
    def _validate_mac(value: str) -> None:
        """Validate that a string looks like a MAC address (xx-xx-xx-xx-xx-xx)."""
        if not _MAC_PATTERN.match(value):
            raise ValueError(f"Invalid MAC address format: {value}")

    async def get_scopes(self) -> list[dict]:
        """Get all DHCP v4 scopes."""
        data = await self._run_ps(
            f"Get-DhcpServerv4Scope | Select-Object {_SCOPE_FIELDS}"
        )
        for scope in data:
            scope["LeaseDuration"] = _normalize_timespan(
                scope.get("LeaseDuration")
            )
        return data

    async def get_scope_statistics(self) -> list[dict]:
        """Get utilization statistics for all scopes."""
        return await self._run_ps(
            f"Get-DhcpServerv4ScopeStatistics | Select-Object {_STATS_FIELDS}"
        )

    async def get_scopes_with_stats(self) -> list[dict]:
        """Get all scopes merged with their utilization statistics."""
        scopes_data, stats_data = await asyncio.gather(
            self.get_scopes(),
            self.get_scope_statistics(),
        )

        stats_by_scope = {s["ScopeId"]: s for s in stats_data}

        for scope in scopes_data:
            scope["statistics"] = stats_by_scope.get(scope["ScopeId"])

        return scopes_data

    async def get_leases(self, scope_id: str) -> list[dict]:
        """Get active leases for a specific scope."""
        self._validate_ip(scope_id)
        data = await self._run_ps(
            f"Get-DhcpServerv4Lease -ScopeId {scope_id}"
            f" | Select-Object {_LEASE_FIELDS}"
        )
        for lease in data:
            lease["LeaseExpiryTime"] = _normalize_datetime(
                lease.get("LeaseExpiryTime")
            )
        return data

    async def get_leases_by_ips(self, ips: list[str]) -> list[dict]:
        """Fetch current leases for specific IPs in one PowerShell call.

        Used by the audit-log event path: the log line is only a trigger,
        this fetch is the source of truth. Absence from the result means
        the server no longer holds a lease for that IP (released,
        expired, or deleted).

        Per-IP errors are caught in PowerShell and returned as data
        (ErrorIP/ErrorId/ErrorCategory/ErrorMessage records) instead of
        failing the process: an error reaching powershell.exe -Command's
        final pipeline exits 1 even under -ErrorAction SilentlyContinue,
        which used to fail the whole batch — with an empty stderr —
        whenever any requested IP had just been released. Python then
        classifies each error: lease-not-found is the expected outcome
        for a released IP (treated as "no lease"), while infrastructure
        failures (service down, RPC, access denied, missing cmdlet)
        raise so the caller retries rather than mistaking an outage for
        "no leases" and deleting them from the cache.
        """
        if not ips:
            return []
        for ip in ips:
            self._validate_ip(ip)
        ip_array = ",".join(f"'{ip}'" for ip in ips)
        command = (
            "$r = foreach ($ip in @(" + ip_array + ")) {"
            " try { Get-DhcpServerv4Lease -IPAddress $ip -ErrorAction Stop"
            " | Select-Object " + _LEASE_FIELDS + " }"
            " catch { [pscustomobject]@{ ErrorIP = $ip;"
            ' ErrorId = "$($_.FullyQualifiedErrorId)";'
            ' ErrorCategory = "$($_.CategoryInfo.Category)";'
            ' ErrorMessage = "$($_.Exception.Message)" } } }; $r'
        )
        data = await self._run_ps(command)
        leases = []
        for record in data:
            if record.get("ErrorIP"):
                self._classify_lease_lookup_error(record)
                continue
            record["LeaseExpiryTime"] = _normalize_datetime(
                record.get("LeaseExpiryTime")
            )
            leases.append(record)
        return leases

    @staticmethod
    def _classify_lease_lookup_error(record: dict) -> None:
        """Raise for infrastructure failures; treat the rest as no-lease.

        A benign default (absent lease) is self-limiting — a wrong call
        is corrected by the next reconciliation sync — whereas failing
        the batch on a benign error wedges the tailer in permanent
        retry. Every swallowed error is logged with full detail so an
        unexpected shape shows up in the service log, not as a silent
        rc=1.
        """
        blob = (
            f"{record.get('ErrorId', '')} {record.get('ErrorMessage', '')}"
        ).lower()
        category = (record.get("ErrorCategory") or "").lower()
        if category in _LOOKUP_INFRA_CATEGORIES or any(
            hint in blob for hint in _LOOKUP_INFRA_HINTS
        ):
            raise PowerShellError(
                f"Lease lookup failed for {record.get('ErrorIP')}: "
                f"{record.get('ErrorMessage')} "
                f"(id={record.get('ErrorId')}, category={record.get('ErrorCategory')})"
            )
        logger.info(
            "No lease for %s (%s / %s: %s)",
            record.get("ErrorIP"),
            record.get("ErrorCategory"),
            record.get("ErrorId"),
            record.get("ErrorMessage"),
        )

    async def get_audit_log_settings(self) -> dict:
        """Audit-log config (Path, Enable, MaxMBFileSize) of the server."""
        data = await self._run_ps(
            "Get-DhcpServerAuditLog | Select-Object Path,Enable,MaxMBFileSize"
        )
        return data[0] if data else {}

    async def enable_audit_log(self) -> None:
        await self._run_ps("Set-DhcpServerAuditLog -Enable $true")

    async def get_reservations(self, scope_id: str) -> list[dict]:
        """Get all reservations for a specific scope."""
        self._validate_ip(scope_id)
        return await self._run_ps(
            f"Get-DhcpServerv4Reservation -ScopeId {scope_id}"
            f" | Select-Object {_RESERVATION_FIELDS}"
        )

    async def add_reservation(
        self,
        scope_id: str,
        ip_address: str,
        client_id: str,
        name: str = "",
        description: str = "",
    ) -> dict:
        """Create a DHCP reservation."""
        self._validate_ip(scope_id)
        self._validate_ip(ip_address)
        self._validate_mac(client_id)
        cmd = (
            f"Add-DhcpServerv4Reservation -ScopeId {scope_id}"
            f" -IPAddress {ip_address} -ClientId '{client_id}'"
        )
        if name:
            safe_name = name.replace("'", "''")
            cmd += f" -Name '{safe_name}'"
        if description:
            safe_desc = description.replace("'", "''")
            cmd += f" -Description '{safe_desc}'"
        cmd += f" -PassThru | Select-Object {_RESERVATION_FIELDS}"
        result = await self._run_ps(cmd)
        return result[0] if result else {}

    async def remove_reservation(
        self, scope_id: str, ip_address: str
    ) -> None:
        """Delete a DHCP reservation.

        -IPAddress uniquely identifies the reservation and is its own
        parameter set; mixing it with -ScopeId/-ClientId fails to bind.
        """
        self._validate_ip(scope_id)
        self._validate_ip(ip_address)
        await self._run_ps(
            f"Remove-DhcpServerv4Reservation -IPAddress {ip_address}"
            f" -Confirm:$false"
        )

    async def remove_lease(self, scope_id: str, ip_address: str) -> None:
        """Release (delete) a DHCP lease."""
        self._validate_ip(scope_id)
        self._validate_ip(ip_address)
        await self._run_ps(
            f"Remove-DhcpServerv4Lease -IPAddress {ip_address} -Confirm:$false"
        )

    async def set_scope_state(self, scope_id: str, state: str) -> None:
        """Activate or deactivate a scope."""
        self._validate_ip(scope_id)
        if state not in ("Active", "Inactive"):
            raise ValueError(f"Invalid scope state: {state}")
        await self._run_ps(
            f"Set-DhcpServerv4Scope -ScopeId {scope_id} -State {state}"
        )

    async def replicate_scope(self, scope_id: str) -> bool:
        """Push a scope's configuration to its failover partner, if any.

        Failover keeps leases in sync on its own, but not configuration:
        reservations, options and scope state stay on the server they
        were changed on until replicated. Returns False when the scope
        isn't in a failover relationship.

        The relationship lookup's error comes back as data rather than
        reaching -Command's final pipeline (which exits rc=1 with empty
        stderr), so a lookup problem is logged instead of failing the
        write that already succeeded.
        """
        self._validate_ip(scope_id)
        result = await self._run_ps(
            "$lookupError = $null; $inFailover = $false; "
            "try { "
            "$rels = @(Get-DhcpServerv4Failover -ErrorAction Stop); "
            f"$inFailover = [bool]($rels | Where-Object {{ $_.ScopeId.IPAddressToString -contains '{scope_id}' }}) "
            "} catch { $lookupError = $_.Exception.Message }; "
            f"if ($inFailover) {{ Invoke-DhcpServerv4FailoverReplication -ScopeId {scope_id} -Force -ErrorAction Stop | Out-Null }}; "
            "[pscustomobject]@{ Replicated = $inFailover; LookupError = $lookupError }"
        )
        status = result[0] if result else {}
        if status.get("LookupError"):
            logger.warning(
                "Couldn't check failover for scope %s, not replicating: %s",
                scope_id, status["LookupError"],
            )
        return bool(status.get("Replicated"))

    async def get_scope_options(self, scope_id: str) -> list[dict]:
        """Get DHCP option values configured for a specific scope."""
        self._validate_ip(scope_id)
        data = await self._run_ps(
            f"Get-DhcpServerv4OptionValue -ScopeId {scope_id}"
            f" | Select-Object {_OPTION_FIELDS}"
        )
        # Value comes as a list from PowerShell; flatten to comma-separated string
        for opt in data:
            val = opt.get("Value")
            if isinstance(val, list):
                opt["Value"] = ", ".join(str(v) for v in val)
            elif val is not None:
                opt["Value"] = str(val)
        return data

    async def search_leases(self, query: str) -> list[dict]:
        """Search leases across all scopes by IP, MAC, or hostname."""
        scopes = await self.get_scopes()
        scope_ids = [s["ScopeId"] for s in scopes]

        lease_tasks = [self.get_leases(sid) for sid in scope_ids]
        lease_results = await asyncio.gather(
            *lease_tasks, return_exceptions=True
        )

        query_lower = query.lower().strip()
        query_normalized = (
            query_lower.replace("-", "").replace(":", "").replace(".", "")
        )

        matching = []
        for result in lease_results:
            if isinstance(result, Exception):
                logger.warning(
                    "Failed to fetch leases from a scope: %s", result
                )
                continue
            for lease in result:
                if _lease_matches(lease, query_lower, query_normalized):
                    matching.append(lease)

        return matching

    async def check_health(self) -> bool:
        """Check if the DHCP server is reachable.

        Cached for health_cache_seconds: every UI tab polls /health, and
        spawning a fresh powershell.exe per poll churns subprocess handles
        on a long-running agent.

        Uses a dedicated semaphore so a long-running sync can't starve
        /health behind the shared PowerShell slots, and single-flights
        concurrent polls so they coalesce into one PowerShell spawn
        instead of each queueing their own.
        """

        def _fresh() -> Union[bool, None]:
            if (
                self._health_cached is not None
                and time.monotonic() - self._health_cache_time
                < settings.health_cache_seconds
            ):
                return self._health_cached
            return None

        cached = _fresh()
        if cached is not None:
            return cached

        async with self._health_lock:
            # Another poll may have refreshed the cache while we waited
            cached = _fresh()
            if cached is not None:
                return cached

            try:
                await self._run_ps(
                    "Get-DhcpServerSetting", semaphore=self._health_semaphore
                )
                ok = True
            except Exception:
                # Any failure (PowerShell error, timeout, spawn failure, bad
                # JSON) means the DHCP server is effectively unreachable.
                ok = False

            self._health_cached = ok
            self._health_cache_time = time.monotonic()
            return ok


def _lease_matches(
    lease: dict, query_lower: str, query_normalized: str
) -> bool:
    """Check if a lease matches the search query."""
    ip = (lease.get("IPAddress") or "").lower()
    if query_lower in ip:
        return True

    hostname = (lease.get("HostName") or "").lower()
    if query_lower in hostname:
        return True

    client_id = (lease.get("ClientId") or "").lower()
    client_id_normalized = (
        client_id.replace("-", "").replace(":", "").replace(".", "")
    )
    if query_normalized in client_id_normalized:
        return True

    return False


if os.environ.get("DORIS_FAKE_DHCP"):
    from .fake_dhcp import FakeDHCPService

    dhcp_service = FakeDHCPService()
    logger.warning("DORIS_FAKE_DHCP is set — serving canned DHCP data")
else:
    dhcp_service = DHCPService()
