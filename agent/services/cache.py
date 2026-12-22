from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import aiosqlite

from ..config import settings
from ..utils import get_memory_mb, normalize_mac
from .dhcp import dhcp_service

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS scopes (
    ScopeId TEXT PRIMARY KEY,
    Name TEXT NOT NULL,
    Description TEXT,
    SubnetMask TEXT NOT NULL,
    StartRange TEXT NOT NULL,
    EndRange TEXT NOT NULL,
    State TEXT NOT NULL,
    LeaseDuration TEXT,
    Type TEXT,
    SuperscopeName TEXT
);

CREATE TABLE IF NOT EXISTS scope_statistics (
    ScopeId TEXT PRIMARY KEY,
    AddressesFree INTEGER NOT NULL,
    AddressesInUse INTEGER NOT NULL,
    ReservedAddress INTEGER NOT NULL,
    PendingOffers INTEGER NOT NULL,
    PercentageInUse REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS leases (
    IPAddress TEXT NOT NULL,
    ScopeId TEXT NOT NULL,
    ClientId TEXT NOT NULL,
    HostName TEXT,
    AddressState TEXT NOT NULL,
    LeaseExpiryTime TEXT,
    ClientType TEXT,
    Description TEXT,
    DnsRR TEXT,
    DnsRegistration TEXT,
    ServerIP TEXT,
    PRIMARY KEY (IPAddress, ScopeId)
);

CREATE TABLE IF NOT EXISTS reservations (
    IPAddress TEXT NOT NULL,
    ScopeId TEXT NOT NULL,
    ClientId TEXT NOT NULL,
    Name TEXT,
    Description TEXT,
    Type TEXT,
    AddressState TEXT,
    PRIMARY KEY (IPAddress, ScopeId)
);

CREATE TABLE IF NOT EXISTS scope_options (
    ScopeId TEXT NOT NULL,
    OptionId INTEGER NOT NULL,
    Name TEXT,
    Value TEXT,
    Type TEXT,
    PRIMARY KEY (ScopeId, OptionId)
);

CREATE TABLE IF NOT EXISTS sync_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    email TEXT PRIMARY KEY,
    is_admin INTEGER NOT NULL DEFAULT 0,
    added_by TEXT,
    added_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS device_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mac TEXT NOT NULL,
    IPAddress TEXT NOT NULL,
    ScopeId TEXT NOT NULL,
    HostName TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS utilization_snapshots (
    timestamp TEXT NOT NULL,
    ScopeId TEXT NOT NULL,
    AddressesInUse INTEGER NOT NULL,
    AddressesFree INTEGER NOT NULL,
    PercentageInUse REAL NOT NULL,
    PRIMARY KEY (timestamp, ScopeId)
);

CREATE INDEX IF NOT EXISTS idx_leases_ip ON leases(IPAddress);
CREATE INDEX IF NOT EXISTS idx_leases_scope ON leases(ScopeId);
CREATE INDEX IF NOT EXISTS idx_leases_hostname ON leases(HostName);
CREATE INDEX IF NOT EXISTS idx_leases_clientid ON leases(ClientId);
CREATE INDEX IF NOT EXISTS idx_reservations_scope ON reservations(ScopeId);
CREATE INDEX IF NOT EXISTS idx_snapshots_time ON utilization_snapshots(timestamp);
CREATE INDEX IF NOT EXISTS idx_device_history_mac ON device_history(mac, last_seen);
CREATE INDEX IF NOT EXISTS idx_device_history_ip ON device_history(IPAddress, last_seen);
"""

# Numbered, idempotent migration steps applied on top of _SCHEMA for
# databases created before a given change. CREATE TABLE IF NOT EXISTS
# alone never alters existing tables, so anything beyond a brand-new
# database needs an entry here. PRAGMA user_version tracks progress.
_MIGRATIONS = [
    "CREATE INDEX IF NOT EXISTS idx_leases_ip ON leases(IPAddress);",
]

# A (mac, ip, scope) seen again within this window extends its existing
# history interval; a longer gap starts a new one. Comfortably above the
# sync cadence so routine syncs always extend.
_HISTORY_GAP_HOURS = 24

# Normalized ClientId for SQL matching: strip separators, lowercase, and
# compare the last 12 hex chars so a leading hardware-type byte is ignored.
_MAC_MATCH_SQL = (
    "substr(replace(replace(replace(lower(ClientId), '-', ''), ':', ''),"
    " '.', ''), -12)"
)

_SCOPE_COLS = [
    "ScopeId", "Name", "Description", "SubnetMask", "StartRange",
    "EndRange", "State", "LeaseDuration", "Type", "SuperscopeName",
]
_STATS_COLS = [
    "ScopeId", "AddressesFree", "AddressesInUse", "ReservedAddress",
    "PendingOffers", "PercentageInUse",
]
_LEASE_COLS = [
    "IPAddress", "ScopeId", "ClientId", "HostName", "AddressState",
    "LeaseExpiryTime", "ClientType", "Description", "DnsRR",
    "DnsRegistration", "ServerIP",
]
_RESERVATION_COLS = [
    "IPAddress", "ScopeId", "ClientId", "Name", "Description",
    "Type", "AddressState",
]
_OPTION_COLS = ["ScopeId", "OptionId", "Name", "Value", "Type"]

_SCOPE_PK = ["ScopeId"]
_STATS_PK = ["ScopeId"]
_LEASE_PK = ["IPAddress", "ScopeId"]
_RESERVATION_PK = ["IPAddress", "ScopeId"]
_OPTION_PK = ["ScopeId", "OptionId"]


def _insert_sql(table: str, cols: list[str]) -> str:
    placeholders = ", ".join("?" for _ in cols)
    col_names = ", ".join(cols)
    return f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})"


def _upsert_sql(table: str, cols: list[str], pk: list[str]) -> str:
    """INSERT ... ON CONFLICT(pk) DO UPDATE, so refreshing existing rows
    in place never leaves the table empty mid-transaction for concurrent
    readers on the shared connection."""
    updates = ", ".join(f"{c} = excluded.{c}" for c in cols if c not in pk)
    return (
        f"{_insert_sql(table, cols)}"
        f" ON CONFLICT({', '.join(pk)}) DO UPDATE SET {updates}"
    )


def _row_values(record: dict, cols: list[str]) -> tuple:
    return tuple(record.get(c) for c in cols)


class CacheService:
    def __init__(self, db_path: str):
        self._db_path = db_path
        self._db: aiosqlite.Connection | None = None
        self._sync_lock = asyncio.Lock()
        self._syncing = False
        self._last_sync: str | None = None
        self._last_event: str | None = None
        self._data_version = 0

    async def init(self):
        self._db = await aiosqlite.connect(self._db_path)
        self._db.row_factory = aiosqlite.Row
        await self._db.executescript(_SCHEMA)
        await self._db.commit()
        await self._migrate()
        self._last_sync = await self._get_meta("last_sync")
        self._last_event = await self._get_meta("last_event")
        version = await self._get_meta("data_version")
        self._data_version = int(version) if version else 0

    async def _migrate(self):
        async with self._db.execute("PRAGMA user_version") as cursor:
            (version,) = await cursor.fetchone()
        for step, script in enumerate(_MIGRATIONS[version:], start=version + 1):
            await self._db.executescript(script)
            await self._db.execute(f"PRAGMA user_version = {step}")
            logger.info("Applied cache migration %d", step)
        await self._db.commit()

    async def _get_meta(self, key: str) -> str | None:
        async with self._db.execute(
            "SELECT value FROM sync_metadata WHERE key = ?", (key,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None

    async def _set_meta(self, key: str, value: str) -> None:
        """Write a sync_metadata key inside the caller's transaction."""
        await self._db.execute(
            "INSERT OR REPLACE INTO sync_metadata (key, value) VALUES (?, ?)",
            (key, value),
        )

    async def _bump_data_version(self) -> None:
        """Mark the cache as changed; the UI invalidates on this counter.

        Runs inside the caller's transaction — the caller commits.
        """
        self._data_version += 1
        await self._set_meta("data_version", str(self._data_version))

    async def _load_fresh_keys(self, keys: list) -> None:
        """Fill the fresh_keys temp table with the given key set.

        The temp table (no column affinity, so TEXT and INTEGER keys both
        compare correctly) keeps stale-row pruning off giant NOT IN
        parameter lists, which would hit SQLite's variable limit on
        large scopes.
        """
        await self._db.execute(
            "CREATE TEMP TABLE IF NOT EXISTS fresh_keys (k)"
        )
        await self._db.execute("DELETE FROM fresh_keys")
        await self._db.executemany(
            "INSERT INTO fresh_keys (k) VALUES (?)", [(k,) for k in keys]
        )

    async def _prune_stale(
        self, table: str, scope_id: str, key_col: str, keys: list
    ) -> None:
        """Delete rows of one scope whose key is absent from the fresh set."""
        await self._load_fresh_keys(keys)
        await self._db.execute(
            f"DELETE FROM {table} WHERE ScopeId = ?"
            f" AND {key_col} NOT IN (SELECT k FROM fresh_keys)",
            (scope_id,),
        )

    async def close(self):
        if self._db:
            await self._db.close()

    async def sync(self) -> dict:
        if self._sync_lock.locked():
            return {"status": "already_running"}

        async with self._sync_lock:
            self._syncing = True
            try:
                return await self._do_sync()
            finally:
                self._syncing = False

    async def _do_sync(self) -> dict:
        logger.info("Starting DHCP data sync...")

        scopes = await dhcp_service.get_scopes()
        stats = await dhcp_service.get_scope_statistics()
        scope_ids = [s["ScopeId"] for s in scopes]

        # Fetch all leases, reservations, and options, throttled to
        # sync_concurrency: a background sync shouldn't monopolize the
        # shared PowerShell slots (or the server's CPU) the way an
        # unbounded fan-out across every scope would.
        sem = asyncio.Semaphore(settings.sync_concurrency)

        async def bounded(coro):
            async with sem:
                return await coro

        lease_tasks = [bounded(dhcp_service.get_leases(sid)) for sid in scope_ids]
        res_tasks = [bounded(dhcp_service.get_reservations(sid)) for sid in scope_ids]
        opt_tasks = [bounded(dhcp_service.get_scope_options(sid)) for sid in scope_ids]
        all_results = await asyncio.gather(
            *lease_tasks, *res_tasks, *opt_tasks, return_exceptions=True
        )

        n = len(scope_ids)
        lease_results = all_results[:n]
        res_results = all_results[n:2 * n]
        opt_results = all_results[2 * n:]

        # Successful fetches keyed by scope; a failed scope keeps its
        # existing cached rows (stale beats vanished) instead of being
        # silently wiped by the stale-row pruning below.
        leases_by_scope: dict[str, list[dict]] = {}
        for i, result in enumerate(lease_results):
            if isinstance(result, Exception):
                logger.warning("Failed to fetch leases for %s: %s", scope_ids[i], result)
                continue
            leases_by_scope[scope_ids[i]] = result

        res_by_scope: dict[str, list[dict]] = {}
        for i, result in enumerate(res_results):
            if isinstance(result, Exception):
                logger.warning("Failed to fetch reservations for %s: %s", scope_ids[i], result)
                continue
            res_by_scope[scope_ids[i]] = result

        opts_by_scope: dict[str, list[dict]] = {}
        for i, result in enumerate(opt_results):
            if isinstance(result, Exception):
                logger.warning("Failed to fetch options for %s: %s", scope_ids[i], result)
                continue
            for opt in result:
                opt["ScopeId"] = scope_ids[i]
            opts_by_scope[scope_ids[i]] = result

        all_leases = [lease for rows in leases_by_scope.values() for lease in rows]
        all_reservations = [r for rows in res_by_scope.values() for r in rows]
        all_options = [o for rows in opts_by_scope.values() for o in rows]

        # Upsert + prune-stale in a single transaction (instead of
        # delete-all + reinsert) so reads interleaved on the shared
        # connection never see empty tables, and rows written by the
        # incremental event path since sync started are superseded,
        # not wiped.
        async with self._db.execute("BEGIN"):
            pass
        try:
            await self._db.executemany(
                _upsert_sql("scopes", _SCOPE_COLS, _SCOPE_PK),
                [_row_values(s, _SCOPE_COLS) for s in scopes],
            )
            await self._db.executemany(
                _upsert_sql("scope_statistics", _STATS_COLS, _STATS_PK),
                [_row_values(s, _STATS_COLS) for s in stats],
            )
            await self._db.executemany(
                _upsert_sql("leases", _LEASE_COLS, _LEASE_PK),
                [_row_values(r, _LEASE_COLS) for r in all_leases],
            )
            await self._db.executemany(
                _upsert_sql("reservations", _RESERVATION_COLS, _RESERVATION_PK),
                [_row_values(r, _RESERVATION_COLS) for r in all_reservations],
            )
            await self._db.executemany(
                _upsert_sql("scope_options", _OPTION_COLS, _OPTION_PK),
                [_row_values(o, _OPTION_COLS) for o in all_options],
            )

            # The scope list is authoritative (a get_scopes failure aborts
            # the sync), so anything outside it — including per-scope rows
            # of deleted scopes — goes.
            await self._load_fresh_keys(scope_ids)
            for table in ("scopes", "scope_statistics", "leases",
                          "reservations", "scope_options"):
                await self._db.execute(
                    f"DELETE FROM {table}"
                    " WHERE ScopeId NOT IN (SELECT k FROM fresh_keys)"
                )

            for sid, rows in leases_by_scope.items():
                await self._prune_stale(
                    "leases", sid, "IPAddress",
                    [r.get("IPAddress") for r in rows],
                )
            for sid, rows in res_by_scope.items():
                await self._prune_stale(
                    "reservations", sid, "IPAddress",
                    [r.get("IPAddress") for r in rows],
                )
            for sid, rows in opts_by_scope.items():
                await self._prune_stale(
                    "scope_options", sid, "OptionId",
                    [r.get("OptionId") for r in rows],
                )

            now = datetime.now(timezone.utc).isoformat()

            # Save utilization snapshots for historical tracking
            for stat in stats:
                await self._db.execute(
                    "INSERT OR REPLACE INTO utilization_snapshots "
                    "(timestamp, ScopeId, AddressesInUse, AddressesFree, PercentageInUse) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        now,
                        stat.get("ScopeId"),
                        stat.get("AddressesInUse", 0),
                        stat.get("AddressesFree", 0),
                        stat.get("PercentageInUse", 0),
                    ),
                )

            # Prune old snapshots
            cutoff = (datetime.now(timezone.utc) - timedelta(days=settings.snapshot_retention_days)).isoformat()
            await self._db.execute(
                "DELETE FROM utilization_snapshots WHERE timestamp < ?", (cutoff,)
            )

            await self._record_device_history(all_leases, now)

            await self._set_meta("last_sync", now)
            await self._bump_data_version()
            await self._db.commit()
            self._last_sync = now
        except Exception:
            await self._db.rollback()
            raise

        logger.info(
            "Sync complete: %d scopes, %d leases, %d reservations, %d options"
            " (agent RSS: %s MB)",
            len(scopes), len(all_leases), len(all_reservations), len(all_options),
            get_memory_mb() or "?",
        )
        return {
            "status": "completed",
            "scopes": len(scopes),
            "leases": len(all_leases),
            "reservations": len(all_reservations),
            "synced_at": self._last_sync,
        }

    async def _record_device_history(self, leases: list[dict], now: str) -> None:
        """Upsert continuous (mac, ip, scope) intervals from this sync.

        A pair seen again within _HISTORY_GAP_HOURS of its latest interval
        extends that interval's last_seen; otherwise a new interval starts.
        Keeps one row per tenancy instead of one per sync.
        """
        latest: dict = {}
        async with self._db.execute(
            "SELECT id, mac, IPAddress, ScopeId, MAX(last_seen) AS last_seen"
            " FROM device_history GROUP BY mac, IPAddress, ScopeId"
        ) as cursor:
            for row in await cursor.fetchall():
                key = (row["mac"], row["IPAddress"], row["ScopeId"])
                latest[key] = (row["id"], row["last_seen"])

        gap = timedelta(hours=_HISTORY_GAP_HOURS)
        now_dt = datetime.fromisoformat(now)
        updates, inserts = [], []
        seen = set()
        for lease in leases:
            mac = normalize_mac(lease.get("ClientId"))
            ip = lease.get("IPAddress")
            scope = lease.get("ScopeId")
            if not mac or not ip or not scope:
                continue
            key = (mac, ip, scope)
            if key in seen:
                continue
            seen.add(key)
            hostname = lease.get("HostName")
            existing = latest.get(key)
            if existing and now_dt - datetime.fromisoformat(existing[1]) < gap:
                updates.append((now, hostname, existing[0]))
            else:
                inserts.append((mac, ip, scope, hostname, now, now))

        if updates:
            await self._db.executemany(
                "UPDATE device_history SET last_seen = ?, HostName = ?"
                " WHERE id = ?",
                updates,
            )
        if inserts:
            await self._db.executemany(
                "INSERT INTO device_history"
                " (mac, IPAddress, ScopeId, HostName, first_seen, last_seen)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                inserts,
            )

        cutoff = (
            now_dt - timedelta(days=settings.device_history_retention_days)
        ).isoformat()
        await self._db.execute(
            "DELETE FROM device_history WHERE last_seen < ?", (cutoff,)
        )

    async def _record_device_observation_row(
        self,
        mac: str,
        ip: str,
        scope: str,
        hostname: str | None,
        seen_at: str,
    ) -> None:
        """Upsert one device-history observation, inside the caller's
        transaction.

        Same interval semantics as the batched full-sync path in
        _record_device_history: a sighting within _HISTORY_GAP_HOURS of
        the latest interval extends it, a longer gap starts a new one.
        Audit-log events can arrive out of order relative to full syncs;
        a sighting at or before the interval's last_seen is a no-op.
        """
        async with self._db.execute(
            "SELECT id, last_seen FROM device_history"
            " WHERE mac = ? AND IPAddress = ? AND ScopeId = ?"
            " ORDER BY last_seen DESC LIMIT 1",
            (mac, ip, scope),
        ) as cursor:
            row = await cursor.fetchone()
        seen_dt = datetime.fromisoformat(seen_at)
        if row:
            last_dt = datetime.fromisoformat(row["last_seen"])
            if seen_dt <= last_dt:
                return
            if seen_dt - last_dt < timedelta(hours=_HISTORY_GAP_HOURS):
                await self._db.execute(
                    "UPDATE device_history SET last_seen = ?,"
                    " HostName = COALESCE(?, HostName) WHERE id = ?",
                    (seen_at, hostname, row["id"]),
                )
                return
        await self._db.execute(
            "INSERT INTO device_history"
            " (mac, IPAddress, ScopeId, HostName, first_seen, last_seen)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (mac, ip, scope, hostname, seen_at, seen_at),
        )

    async def apply_lease_refresh(
        self,
        fetched: list[dict],
        requested_ips: list[str],
        observations: list[tuple] = (),
    ) -> None:
        """Apply a targeted lease refresh from the audit-log event path.

        Upserts the leases the DHCP server returned for the requested
        IPs and deletes rows for requested IPs it no longer has a lease
        for (released/expired/deleted). Deletes match on IPAddress alone
        rather than the (IPAddress, ScopeId) primary key: one IP holds at
        most one lease per server, so this also heals a row stranded
        under an old ScopeId when an address moves between scopes.

        observations are (mac, ip, scope, hostname, seen_at) tuples from
        audit events, applied to device history with the event's own
        timestamp.
        """
        now = datetime.now(timezone.utc).isoformat()
        async with self._db.execute("BEGIN"):
            pass
        try:
            if fetched:
                await self._db.executemany(
                    "DELETE FROM leases WHERE IPAddress = ? AND ScopeId != ?",
                    [(r.get("IPAddress"), r.get("ScopeId")) for r in fetched],
                )
                await self._db.executemany(
                    _upsert_sql("leases", _LEASE_COLS, _LEASE_PK),
                    [_row_values(r, _LEASE_COLS) for r in fetched],
                )
            returned = {r.get("IPAddress") for r in fetched}
            missing = [ip for ip in requested_ips if ip not in returned]
            if missing:
                await self._db.executemany(
                    "DELETE FROM leases WHERE IPAddress = ?",
                    [(ip,) for ip in missing],
                )
            for mac, ip, scope, hostname, seen_at in observations:
                await self._record_device_observation_row(
                    mac, ip, scope, hostname, seen_at
                )
            await self._set_meta("last_event", now)
            await self._bump_data_version()
            await self._db.commit()
            self._last_event = now
        except Exception:
            await self._db.rollback()
            raise

    async def refresh_statistics(self) -> bool:
        """Cheap between-sync refresh of scope statistics (one PowerShell
        call for all scopes). Returns True when the set of ScopeIds no
        longer matches the cached scopes table — the tripwire for scope
        add/remove outside Doris; the caller should run a full sync.
        """
        stats = await dhcp_service.get_scope_statistics()
        fetched_ids = {s.get("ScopeId") for s in stats}
        async with self._db.execute("SELECT ScopeId FROM scopes") as cursor:
            cached_ids = {row[0] for row in await cursor.fetchall()}

        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        # Snapshot at roughly the pre-incremental cadence, not every
        # stats refresh — 5-minute datapoints would grow the table ~6x
        # without improving the utilization charts.
        last_snap = await self._get_meta("last_snapshot")
        take_snapshot = (
            not last_snap
            or now_dt - datetime.fromisoformat(last_snap)
            >= timedelta(minutes=settings.snapshot_interval_minutes)
        )

        async with self._db.execute("BEGIN"):
            pass
        try:
            await self._db.executemany(
                _upsert_sql("scope_statistics", _STATS_COLS, _STATS_PK),
                [_row_values(s, _STATS_COLS) for s in stats],
            )
            if take_snapshot:
                await self._db.executemany(
                    "INSERT OR REPLACE INTO utilization_snapshots "
                    "(timestamp, ScopeId, AddressesInUse, AddressesFree, PercentageInUse) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [
                        (
                            now,
                            s.get("ScopeId"),
                            s.get("AddressesInUse", 0),
                            s.get("AddressesFree", 0),
                            s.get("PercentageInUse", 0),
                        )
                        for s in stats
                    ],
                )
                cutoff = (
                    now_dt - timedelta(days=settings.snapshot_retention_days)
                ).isoformat()
                await self._db.execute(
                    "DELETE FROM utilization_snapshots WHERE timestamp < ?",
                    (cutoff,),
                )
                await self._set_meta("last_snapshot", now)
            await self._bump_data_version()
            await self._db.commit()
        except Exception:
            await self._db.rollback()
            raise

        return fetched_ids != cached_ids

    async def get_tail_position(self) -> tuple[str, int] | None:
        value = await self._get_meta("tail_position")
        if not value:
            return None
        try:
            filename, offset = value.rsplit(":", 1)
            return filename, int(offset)
        except ValueError:
            return None

    async def set_tail_position(self, filename: str, offset: int) -> None:
        await self._set_meta("tail_position", f"{filename}:{offset}")
        await self._db.commit()

    async def get_device_leases(self, mac_hex: str) -> list[dict]:
        async with self._db.execute(
            f"SELECT * FROM leases WHERE {_MAC_MATCH_SQL} = ?", (mac_hex,)
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_device_reservations(self, mac_hex: str) -> list[dict]:
        async with self._db.execute(
            f"SELECT * FROM reservations WHERE {_MAC_MATCH_SQL} = ?", (mac_hex,)
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_device_hostnames(self, mac_hex: str) -> list[str]:
        """Distinct hostnames this MAC has used (current + historical)."""
        names: list[str] = []
        async with self._db.execute(
            f"SELECT DISTINCT HostName FROM leases WHERE {_MAC_MATCH_SQL} = ?"
            " AND HostName IS NOT NULL AND HostName != ''"
            " UNION SELECT DISTINCT HostName FROM device_history"
            " WHERE mac = ? AND HostName IS NOT NULL AND HostName != ''",
            (mac_hex, mac_hex),
        ) as cursor:
            for row in await cursor.fetchall():
                names.append(row[0])
        return sorted(names, key=str.lower)

    async def get_ip_leases(self, ip: str) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM leases WHERE IPAddress = ?", (ip,)
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_ip_reservations(self, ip: str) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM reservations WHERE IPAddress = ?", (ip,)
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_ip_history(self, ip: str, limit: int = 500) -> list[dict]:
        async with self._db.execute(
            "SELECT mac, ScopeId, HostName, first_seen, last_seen"
            " FROM device_history WHERE IPAddress = ?"
            " ORDER BY last_seen DESC LIMIT ?",
            (ip, limit),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_device_history(self, mac_hex: str, limit: int = 500) -> list[dict]:
        async with self._db.execute(
            "SELECT IPAddress, ScopeId, HostName, first_seen, last_seen"
            " FROM device_history WHERE mac = ?"
            " ORDER BY last_seen DESC LIMIT ?",
            (mac_hex, limit),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    def get_sync_status(self) -> dict:
        return {
            "last_sync": self._last_sync,
            "last_event": self._last_event,
            "data_version": self._data_version,
            "syncing": self._syncing,
        }

    async def get_scopes_with_stats(self) -> list[dict]:
        async with self._db.execute("SELECT * FROM scopes") as cursor:
            scopes = [dict(row) for row in await cursor.fetchall()]

        async with self._db.execute("SELECT * FROM scope_statistics") as cursor:
            stats = {row["ScopeId"]: dict(row) for row in await cursor.fetchall()}

        for scope in scopes:
            scope["statistics"] = stats.get(scope["ScopeId"])
        return scopes

    async def get_scope_with_stats(self, scope_id: str) -> dict | None:
        async with self._db.execute(
            "SELECT * FROM scopes WHERE ScopeId = ?", (scope_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        scope = dict(row)
        async with self._db.execute(
            "SELECT * FROM scope_statistics WHERE ScopeId = ?", (scope_id,)
        ) as cursor:
            stats = await cursor.fetchone()
        scope["statistics"] = dict(stats) if stats else None
        return scope

    async def get_all_leases(self) -> list[dict]:
        async with self._db.execute("SELECT * FROM leases") as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_leases(self, scope_id: str) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM leases WHERE ScopeId = ?", (scope_id,)
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_reservations(self, scope_id: str) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM reservations WHERE ScopeId = ?", (scope_id,)
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_scope_options(self, scope_id: str) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM scope_options WHERE ScopeId = ?", (scope_id,)
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_all_reservations(self) -> list[dict]:
        async with self._db.execute("SELECT * FROM reservations") as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def refresh_reservations(self, scope_id: str) -> None:
        """Re-fetch reservations for a single scope from the DHCP server."""
        try:
            fresh = await dhcp_service.get_reservations(scope_id)
        except Exception:
            logger.warning("Failed to refresh reservations for %s", scope_id)
            return
        await self._db.executemany(
            _upsert_sql("reservations", _RESERVATION_COLS, _RESERVATION_PK),
            [_row_values(r, _RESERVATION_COLS) for r in fresh],
        )
        await self._prune_stale(
            "reservations", scope_id, "IPAddress",
            [r.get("IPAddress") for r in fresh],
        )
        await self._bump_data_version()
        await self._db.commit()

    async def refresh_leases(self, scope_id: str) -> None:
        """Re-fetch leases for a single scope from the DHCP server."""
        try:
            fresh = await dhcp_service.get_leases(scope_id)
        except Exception:
            logger.warning("Failed to refresh leases for %s", scope_id)
            return
        await self._db.executemany(
            _upsert_sql("leases", _LEASE_COLS, _LEASE_PK),
            [_row_values(r, _LEASE_COLS) for r in fresh],
        )
        await self._prune_stale(
            "leases", scope_id, "IPAddress",
            [r.get("IPAddress") for r in fresh],
        )
        await self._bump_data_version()
        await self._db.commit()

    async def refresh_scopes(self) -> None:
        """Re-fetch all scopes and statistics from the DHCP server."""
        try:
            scopes = await dhcp_service.get_scopes()
            stats = await dhcp_service.get_scope_statistics()
        except Exception:
            logger.warning("Failed to refresh scopes")
            return
        await self._db.executemany(
            _upsert_sql("scopes", _SCOPE_COLS, _SCOPE_PK),
            [_row_values(s, _SCOPE_COLS) for s in scopes],
        )
        await self._db.executemany(
            _upsert_sql("scope_statistics", _STATS_COLS, _STATS_PK),
            [_row_values(s, _STATS_COLS) for s in stats],
        )
        await self._load_fresh_keys([s.get("ScopeId") for s in scopes])
        for table in ("scopes", "scope_statistics"):
            await self._db.execute(
                f"DELETE FROM {table}"
                " WHERE ScopeId NOT IN (SELECT k FROM fresh_keys)"
            )
        await self._bump_data_version()
        await self._db.commit()

    async def get_utilization_history(self, hours: int = 168) -> list[dict]:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        async with self._db.execute(
            "SELECT timestamp, ScopeId, AddressesInUse, AddressesFree, PercentageInUse "
            "FROM utilization_snapshots WHERE timestamp >= ? ORDER BY timestamp",
            (cutoff,),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def list_users(self) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM users ORDER BY added_at"
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_user(self, email: str) -> dict | None:
        async with self._db.execute(
            "SELECT * FROM users WHERE email = ?", (email.lower(),)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def count_users(self) -> int:
        async with self._db.execute("SELECT COUNT(*) FROM users") as cursor:
            row = await cursor.fetchone()
            return row[0]

    async def add_user(self, email: str, is_admin: bool, added_by: str | None) -> None:
        await self._db.execute(
            "INSERT INTO users (email, is_admin, added_by, added_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(email) DO UPDATE SET is_admin = excluded.is_admin",
            (
                email.lower(),
                int(is_admin),
                added_by,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        await self._db.commit()

    async def remove_user(self, email: str) -> None:
        await self._db.execute(
            "DELETE FROM users WHERE email = ?", (email.lower(),)
        )
        await self._db.commit()

    async def global_search(self, query: str, limit: int = 20) -> dict:
        """Search across scopes, leases, and reservations."""
        q = f"%{query}%"
        q_norm = query.lower().replace("-", "").replace(":", "").replace(".", "")
        q_norm_like = f"%{q_norm}%"

        async with self._db.execute(
            "SELECT * FROM scopes WHERE Name LIKE ? OR ScopeId LIKE ? OR Description LIKE ? LIMIT ?",
            (q, q, q, limit),
        ) as cursor:
            scopes = [dict(row) for row in await cursor.fetchall()]

        async with self._db.execute(
            "SELECT * FROM leases WHERE IPAddress LIKE ? OR HostName LIKE ? "
            "OR REPLACE(REPLACE(REPLACE(LOWER(ClientId), '-', ''), ':', ''), '.', '') LIKE ? LIMIT ?",
            (q, q, q_norm_like, limit),
        ) as cursor:
            leases = [dict(row) for row in await cursor.fetchall()]

        async with self._db.execute(
            "SELECT * FROM reservations WHERE IPAddress LIKE ? OR Name LIKE ? "
            "OR REPLACE(REPLACE(REPLACE(LOWER(ClientId), '-', ''), ':', ''), '.', '') LIKE ? LIMIT ?",
            (q, q, q_norm_like, limit),
        ) as cursor:
            reservations = [dict(row) for row in await cursor.fetchall()]

        return {"scopes": scopes, "leases": leases, "reservations": reservations}

    async def get_leases_by_hostname(self, hostname: str) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM leases WHERE HostName = ? COLLATE NOCASE", (hostname,)
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def search_leases(self, query: str) -> list[dict]:
        query_like = f"%{query}%"
        # Normalize query for MAC search: strip separators
        query_normalized = query.lower().replace("-", "").replace(":", "").replace(".", "")
        query_norm_like = f"%{query_normalized}%"

        sql = """
            SELECT * FROM leases
            WHERE IPAddress LIKE ?
               OR HostName LIKE ?
               OR REPLACE(REPLACE(REPLACE(LOWER(ClientId), '-', ''), ':', ''), '.', '') LIKE ?
        """
        async with self._db.execute(sql, (query_like, query_like, query_norm_like)) as cursor:
            return [dict(row) for row in await cursor.fetchall()]


cache_service = CacheService(settings.cache_db_path)
