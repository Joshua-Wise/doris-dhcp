"""Tails the Windows DHCP audit log and applies lease changes to the
cache incrementally, so the UI stays current between reconciliation
syncs.

The audit line is only a trigger: affected IPs are batched and
re-fetched authoritatively via Get-DhcpServerv4Lease, so reprocessing a
line twice is idempotent and sloppy tail positions after restarts are
safe. Events that tie a MAC to an IP (assign/renew) also feed device
history with the log line's own timestamp, giving event-accurate
tenancy intervals instead of sync-cadence snapshots.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path

from ..config import settings
from ..utils import normalize_mac
from .audit_parser import LeaseEvent, parse_line
from .cache import cache_service
from .dhcp import dhcp_service

logger = logging.getLogger(__name__)

_DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# The DHCP service writes the log as ANSI; cp1252 matches mbcs on the
# en-US servers this targets and is deterministic for tests on macOS.
_ENCODING = "cp1252"

_ERROR_THRESHOLD = 3  # consecutive failures before state flips to error
_BACKOFF_MAX_SECONDS = 300
_RECHECK_DISABLED_SECONDS = 300


def _today_log_name() -> str:
    return f"DhcpSrvLog-{_DAY_NAMES[datetime.now().weekday()]}.log"


class AuditTailer:
    def __init__(self):
        self._task: asyncio.Task | None = None
        self._state = "disabled"
        self._detail: str | None = None
        self._log_dir: Path | None = None
        self._fixed_file: Path | None = None  # replay/override single-file mode
        self._current_file: str | None = None
        self._offset = 0
        self._partial = ""
        self._resume_checked = False
        self._pending: dict[str, tuple] = {}  # ip -> (mac_hex|None, hostname|None, ts)
        self._saved_position: tuple[str, int] | None = None
        self._consecutive_failures = 0

    # -- public surface ------------------------------------------------

    @property
    def healthy(self) -> bool:
        """True while events are flowing; the sync loop stretches to the
        long reconciliation interval only when this holds."""
        return self._state == "running"

    def get_status(self) -> dict:
        return {"tailer_state": self._state, "tailer_detail": self._detail}

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    # -- supervision ---------------------------------------------------

    async def _run(self) -> None:
        if not settings.audit_tail_enabled:
            self._state = "disabled"
            self._detail = "Disabled by DORIS_AUDIT_TAIL_ENABLED"
            return
        if sys.platform != "win32" and not settings.audit_log_path:
            self._state = "unsupported"
            self._detail = "No Windows DHCP server on this host and no audit_log_path override"
            return

        while True:
            try:
                if self._log_dir is None and self._fixed_file is None:
                    resolved = await self._resolve_target()
                    if not resolved:
                        # Audit logging off on the server; re-check so an
                        # admin enabling it is picked up without a restart.
                        await asyncio.sleep(_RECHECK_DISABLED_SECONDS)
                        continue
                await self._poll_once()
                self._consecutive_failures = 0
                if self._state != "running":
                    self._state = "running"
                    self._detail = None
                    logger.info("Audit-log tailer running")
                await asyncio.sleep(settings.audit_log_poll_seconds)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._consecutive_failures += 1
                if self._consecutive_failures >= _ERROR_THRESHOLD:
                    self._state = "error"
                    self._detail = f"{type(exc).__name__}: {exc}"
                delay = min(
                    _BACKOFF_MAX_SECONDS,
                    5 * 2 ** (self._consecutive_failures - 1),
                )
                logger.warning(
                    "Audit tailer failure #%d (%s); retrying in %ds",
                    self._consecutive_failures, exc, delay,
                )
                await asyncio.sleep(delay)

    async def _resolve_target(self) -> bool:
        """Locate the audit log. Returns False when logging is disabled
        on the server (state set accordingly)."""
        if settings.audit_log_path:
            path = Path(settings.audit_log_path)
            if path.suffix.lower() == ".log":
                self._fixed_file = path
            else:
                self._log_dir = path
            return True

        info = await dhcp_service.get_audit_log_settings()
        if not info.get("Enable", False):
            if settings.audit_log_autoenable:
                logger.info("Audit logging disabled; enabling (audit_log_autoenable)")
                await dhcp_service.enable_audit_log()
                info = await dhcp_service.get_audit_log_settings()
            if not info.get("Enable", False):
                self._state = "disabled"
                self._detail = (
                    "DHCP audit logging is disabled on the server. Enable it"
                    " with: Set-DhcpServerAuditLog -Enable $true"
                )
                return False
        path = info.get("Path") or r"C:\Windows\system32\dhcp"
        self._log_dir = Path(path)
        logger.info("Tailing DHCP audit logs in %s", self._log_dir)
        return True

    # -- tailing -------------------------------------------------------

    def _target_path(self) -> Path:
        if self._fixed_file is not None:
            return self._fixed_file
        return self._log_dir / _today_log_name()

    async def _poll_once(self) -> None:
        target = self._target_path()

        if self._current_file is None:
            await self._position_at_start(target)
        elif target.name != self._current_file:
            # Midnight rotation: drain what the old day-file got between
            # our last poll and the switch, then start today's from 0.
            old = (self._fixed_file or self._log_dir / self._current_file)
            await self._read_new_lines(old)
            self._current_file = target.name
            self._offset = 0
            self._partial = ""

        await self._read_new_lines(target)

        if self._pending:
            # Let the DHCP service finish its write burst, catch the
            # stragglers, then apply everything in one batch.
            await asyncio.sleep(settings.event_batch_seconds)
            await self._read_new_lines(target)
            await self._flush()

        position = (self._current_file, self._offset)
        if position != self._saved_position:
            await cache_service.set_tail_position(*position)
            self._saved_position = position

    async def _position_at_start(self, target: Path) -> None:
        """First poll after startup: resume a same-file offset, else seek
        to EOF — the startup full sync already covers the backlog."""
        self._current_file = target.name
        saved = await cache_service.get_tail_position()
        if saved and saved[0] == target.name:
            self._offset = saved[1]
        else:
            self._offset = await asyncio.to_thread(self._file_size, target)
        self._partial = ""

    @staticmethod
    def _file_size(path: Path) -> int:
        try:
            return path.stat().st_size
        except FileNotFoundError:
            return 0

    async def _read_new_lines(self, path: Path) -> None:
        data, new_offset = await asyncio.to_thread(
            self._read_from, path, self._offset
        )
        if new_offset < self._offset:
            # File shrank under us: the DHCP service recreated or
            # overwrote it (weekly reuse, logging pause on low disk).
            # Reparse from the top — event processing is idempotent.
            self._partial = ""
            data, new_offset = await asyncio.to_thread(self._read_from, path, 0)
        self._offset = new_offset
        if not data:
            return

        text = self._partial + data.decode(_ENCODING, errors="replace")
        lines = text.split("\n")
        self._partial = lines.pop()  # "" when data ended on a newline
        for line in lines:
            event = parse_line(line)
            if event:
                self._dispatch(event)

    @staticmethod
    def _read_from(path: Path, offset: int) -> tuple[bytes, int]:
        try:
            with open(path, "rb") as f:
                size = f.seek(0, 2)
                if size < offset:
                    return b"", size
                f.seek(offset)
                data = f.read()
                return data, offset + len(data)
        except FileNotFoundError:
            # Today's file may not exist until the first event lands
            return b"", 0

    def _dispatch(self, event: LeaseEvent) -> None:
        if not event.lease_affecting:
            return
        mac = normalize_mac(event.mac_raw) if event.history_relevant else None
        self._pending[event.ip] = (mac, event.hostname, event.timestamp_utc)

    async def _flush(self) -> None:
        pending, self._pending = self._pending, {}
        ips = list(pending)
        try:
            for start in range(0, len(ips), settings.event_batch_max_ips):
                chunk = ips[start:start + settings.event_batch_max_ips]
                fetched = await dhcp_service.get_leases_by_ips(chunk)
                # Device history needs a ScopeId, which the audit line
                # lacks — take it from the authoritative lease row.
                observations = []
                for lease in fetched:
                    obs = pending.get(lease.get("IPAddress"))
                    if obs and obs[0]:
                        mac, hostname, ts = obs
                        observations.append((
                            mac,
                            lease.get("IPAddress"),
                            lease.get("ScopeId"),
                            hostname or lease.get("HostName"),
                            ts,
                        ))
                await cache_service.apply_lease_refresh(
                    fetched, chunk, observations
                )
            logger.info("Applied %d lease event(s) from audit log", len(ips))
        except Exception:
            # Put the batch back so the supervisor's retry re-applies it
            for ip, obs in pending.items():
                self._pending.setdefault(ip, obs)
            raise


audit_tailer = AuditTailer()
