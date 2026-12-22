from datetime import datetime, timedelta, timezone

from tests.conftest import make_lease, make_scope, make_stat


async def rows(cache, sql, *params):
    async with cache._db.execute(sql, params) as cursor:
        return [dict(r) for r in await cursor.fetchall()]


async def test_full_sync_populates_tables(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0"), make_scope("10.2.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0"), make_stat("10.2.0.0")]
    fake_dhcp.leases = {
        "10.1.0.0": [make_lease("10.1.0.20", "10.1.0.0")],
        "10.2.0.0": [make_lease("10.2.0.30", "10.2.0.0", mac="AA-BB-CC-DD-EE-02")],
    }
    result = await cache.sync()
    assert result["status"] == "completed"
    assert result["scopes"] == 2
    assert result["leases"] == 2
    assert len(await rows(cache, "SELECT * FROM leases")) == 2


async def test_sync_removes_stale_rows(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0")]
    fake_dhcp.leases = {
        "10.1.0.0": [
            make_lease("10.1.0.20", "10.1.0.0"),
            make_lease("10.1.0.21", "10.1.0.0", mac="AA-BB-CC-DD-EE-02"),
        ]
    }
    await cache.sync()

    fake_dhcp.leases = {"10.1.0.0": [make_lease("10.1.0.20", "10.1.0.0")]}
    await cache.sync()

    remaining = await rows(cache, "SELECT IPAddress FROM leases")
    assert [r["IPAddress"] for r in remaining] == ["10.1.0.20"]


async def test_sync_keeps_rows_of_failed_scope(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0"), make_scope("10.2.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0"), make_stat("10.2.0.0")]
    fake_dhcp.leases = {
        "10.1.0.0": [make_lease("10.1.0.20", "10.1.0.0")],
        "10.2.0.0": [make_lease("10.2.0.30", "10.2.0.0")],
    }
    await cache.sync()

    # Second sync: scope 10.2.0.0's lease fetch blows up. Its cached
    # lease must survive (stale beats vanished).
    fake_dhcp.leases = {
        "10.1.0.0": [make_lease("10.1.0.20", "10.1.0.0")],
        "10.2.0.0": RuntimeError("powershell timeout"),
    }
    await cache.sync()

    remaining = {r["IPAddress"] for r in await rows(cache, "SELECT IPAddress FROM leases")}
    assert remaining == {"10.1.0.20", "10.2.0.30"}


async def test_sync_removes_deleted_scope_and_its_rows(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0"), make_scope("10.2.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0"), make_stat("10.2.0.0")]
    fake_dhcp.leases = {
        "10.1.0.0": [make_lease("10.1.0.20", "10.1.0.0")],
        "10.2.0.0": [make_lease("10.2.0.30", "10.2.0.0")],
    }
    await cache.sync()

    fake_dhcp.scopes = [make_scope("10.1.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0")]
    fake_dhcp.leases = {"10.1.0.0": [make_lease("10.1.0.20", "10.1.0.0")]}
    await cache.sync()

    assert [r["ScopeId"] for r in await rows(cache, "SELECT ScopeId FROM scopes")] == ["10.1.0.0"]
    assert [r["IPAddress"] for r in await rows(cache, "SELECT IPAddress FROM leases")] == ["10.1.0.20"]


async def test_data_version_bumps_on_sync(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0")]
    before = cache.get_sync_status()["data_version"]
    await cache.sync()
    after = cache.get_sync_status()["data_version"]
    assert after == before + 1


async def test_data_version_survives_restart(tmp_path, fake_dhcp):
    from agent.services.cache import CacheService

    db = str(tmp_path / "cache.db")
    service = CacheService(db)
    await service.init()
    fake_dhcp.scopes = [make_scope("10.1.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0")]
    await service.sync()
    version = service.get_sync_status()["data_version"]
    await service.close()

    service2 = CacheService(db)
    await service2.init()
    assert service2.get_sync_status()["data_version"] == version
    await service2.close()


async def test_apply_lease_refresh_upserts_and_deletes(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0")]
    fake_dhcp.leases = {
        "10.1.0.0": [
            make_lease("10.1.0.20", "10.1.0.0"),
            make_lease("10.1.0.21", "10.1.0.0", mac="AA-BB-CC-DD-EE-02"),
        ]
    }
    await cache.sync()
    version = cache.get_sync_status()["data_version"]

    # .20 renewed (still present, new expiry), .21 released (absent),
    # .22 newly leased.
    renewed = make_lease("10.1.0.20", "10.1.0.0")
    renewed["LeaseExpiryTime"] = "2026-08-13T10:00:00+00:00"
    new = make_lease("10.1.0.22", "10.1.0.0", mac="AA-BB-CC-DD-EE-03")
    await cache.apply_lease_refresh(
        [renewed, new], ["10.1.0.20", "10.1.0.21", "10.1.0.22"]
    )

    leases = {r["IPAddress"]: r for r in await rows(cache, "SELECT * FROM leases")}
    assert set(leases) == {"10.1.0.20", "10.1.0.22"}
    assert leases["10.1.0.20"]["LeaseExpiryTime"] == "2026-08-13T10:00:00+00:00"

    status = cache.get_sync_status()
    assert status["data_version"] == version + 1
    assert status["last_event"] is not None


async def test_apply_lease_refresh_heals_moved_scope(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0")]
    fake_dhcp.leases = {"10.1.0.0": [make_lease("10.1.0.20", "10.1.0.0")]}
    await cache.sync()

    moved = make_lease("10.1.0.20", "10.9.0.0")
    await cache.apply_lease_refresh([moved], ["10.1.0.20"])

    leases = await rows(cache, "SELECT * FROM leases WHERE IPAddress = '10.1.0.20'")
    assert len(leases) == 1
    assert leases[0]["ScopeId"] == "10.9.0.0"


async def test_apply_lease_refresh_records_observations(cache, fake_dhcp):
    seen = datetime.now(timezone.utc).isoformat()
    lease = make_lease("10.1.0.20", "10.1.0.0")
    await cache.apply_lease_refresh(
        [lease], ["10.1.0.20"],
        observations=[("aabbccddee01", "10.1.0.20", "10.1.0.0", "host1", seen)],
    )
    history = await rows(cache, "SELECT * FROM device_history")
    assert len(history) == 1
    assert history[0]["mac"] == "aabbccddee01"
    assert history[0]["first_seen"] == seen


async def test_device_observation_extends_and_gaps(cache):
    t0 = datetime.now(timezone.utc)
    args = ("aabbccddee01", "10.1.0.20", "10.1.0.0", "host1")

    await cache._record_device_observation_row(*args, t0.isoformat())
    # 1 hour later: extends
    await cache._record_device_observation_row(*args, (t0 + timedelta(hours=1)).isoformat())
    history = await rows(cache, "SELECT * FROM device_history")
    assert len(history) == 1
    assert history[0]["last_seen"] == (t0 + timedelta(hours=1)).isoformat()

    # out-of-order event: no-op, last_seen not regressed
    await cache._record_device_observation_row(*args, (t0 + timedelta(minutes=30)).isoformat())
    history = await rows(cache, "SELECT * FROM device_history")
    assert len(history) == 1
    assert history[0]["last_seen"] == (t0 + timedelta(hours=1)).isoformat()

    # 25h later: new interval
    await cache._record_device_observation_row(*args, (t0 + timedelta(hours=26)).isoformat())
    history = await rows(cache, "SELECT * FROM device_history ORDER BY first_seen")
    assert len(history) == 2


async def test_refresh_statistics_updates_and_flags_scope_change(cache, fake_dhcp):
    fake_dhcp.scopes = [make_scope("10.1.0.0")]
    fake_dhcp.stats = [make_stat("10.1.0.0", in_use=5)]
    await cache.sync()

    fake_dhcp.stats = [make_stat("10.1.0.0", in_use=9)]
    changed = await cache.refresh_statistics()
    assert changed is False
    stats = await rows(cache, "SELECT * FROM scope_statistics")
    assert stats[0]["AddressesInUse"] == 9

    # A scope appears that the cache doesn't know: tripwire fires
    fake_dhcp.stats = [make_stat("10.1.0.0"), make_stat("10.3.0.0")]
    assert await cache.refresh_statistics() is True


async def test_tail_position_roundtrip(cache):
    assert await cache.get_tail_position() is None
    await cache.set_tail_position("DhcpSrvLog-Mon.log", 12345)
    assert await cache.get_tail_position() == ("DhcpSrvLog-Mon.log", 12345)


async def test_migration_applies_to_existing_db(tmp_path, fake_dhcp):
    import aiosqlite
    from agent.services.cache import CacheService, _SCHEMA, _MIGRATIONS

    # Simulate a pre-migration database: schema only, user_version 0
    db_path = str(tmp_path / "old.db")
    db = await aiosqlite.connect(db_path)
    await db.executescript(_SCHEMA.replace(
        "CREATE INDEX IF NOT EXISTS idx_leases_ip ON leases(IPAddress);\n", ""
    ))
    await db.commit()
    await db.close()

    service = CacheService(db_path)
    await service.init()
    async with service._db.execute("PRAGMA user_version") as cursor:
        (version,) = await cursor.fetchone()
    assert version == len(_MIGRATIONS)
    async with service._db.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name='idx_leases_ip'"
    ) as cursor:
        assert await cursor.fetchone() is not None
    await service.close()
