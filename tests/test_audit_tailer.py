import pytest

from agent.config import settings
from agent.services import audit_tailer as tailer_mod
from tests.conftest import make_lease

PREAMBLE = (
    "\t\tMicrosoft DHCP Service Activity Log\n"
    "\n"
    "Event ID  Meaning\n"
    "10\tA new IP address was leased to a client.\n"
    "\n"
    "ID,Date,Time,Description,IP Address,Host Name,MAC Address,User Name,"
    " TransactionID, QResult,Probationtime, CorrelationID,Dhcid,"
    "VendorClass(Hex),VendorClass(ASCII),UserClass(Hex),UserClass(ASCII),"
    "RelayAgentInformation,DnsRegError.\n"
)


def event_line(ip, eid=10, mac="AABBCCDDEE01", host="host1.local", time="07:32:15"):
    return f"{eid},08/11/26,{time},Assign,{ip},{host},{mac},,1,0,,,,,,,,,0\n"


async def rows(cache, sql, *params):
    async with cache._db.execute(sql, params) as cursor:
        return [dict(r) for r in await cursor.fetchall()]


@pytest.fixture
async def tailer(tmp_path, cache, fake_dhcp, monkeypatch):
    monkeypatch.setattr(tailer_mod, "cache_service", cache)
    monkeypatch.setattr(tailer_mod, "dhcp_service", fake_dhcp)
    monkeypatch.setattr(settings, "event_batch_seconds", 0.0)
    monkeypatch.setattr(tailer_mod, "_today_log_name", lambda: "DhcpSrvLog-Mon.log")
    t = tailer_mod.AuditTailer()
    t._log_dir = tmp_path / "dhcp"
    t._log_dir.mkdir()
    return t


def log_file(tailer, name="DhcpSrvLog-Mon.log"):
    return tailer._log_dir / name


async def test_appended_event_applied_to_cache(tailer, cache, fake_dhcp):
    log = log_file(tailer)
    log.write_text(PREAMBLE, encoding="cp1252")
    await tailer._poll_once()  # positions at EOF, applies nothing

    fake_dhcp.leases_by_ip["10.1.0.20"] = make_lease("10.1.0.20", "10.1.0.0")
    with log.open("a", encoding="cp1252") as f:
        f.write(event_line("10.1.0.20"))
    version = cache.get_sync_status()["data_version"]
    await tailer._poll_once()

    leases = await rows(cache, "SELECT * FROM leases")
    assert [l["IPAddress"] for l in leases] == ["10.1.0.20"]
    history = await rows(cache, "SELECT * FROM device_history")
    assert len(history) == 1
    assert history[0]["mac"] == "aabbccddee01"
    status = cache.get_sync_status()
    assert status["data_version"] == version + 1
    assert status["last_event"] is not None
    assert await cache.get_tail_position() == ("DhcpSrvLog-Mon.log", log.stat().st_size)


async def test_release_deletes_lease_without_history(tailer, cache, fake_dhcp):
    # Cache holds a lease; a release event arrives and the server no
    # longer returns that IP.
    lease = make_lease("10.1.0.30", "10.1.0.0")
    await cache.apply_lease_refresh([lease], ["10.1.0.30"])
    await rows(cache, "DELETE FROM device_history")

    log = log_file(tailer)
    log.write_text(PREAMBLE, encoding="cp1252")
    await tailer._poll_once()
    with log.open("a", encoding="cp1252") as f:
        f.write(f"12,08/11/26,08:01:30,Release,10.1.0.30,,,,1,0,,,,,,,,,0\n")
    await tailer._poll_once()

    assert await rows(cache, "SELECT * FROM leases") == []
    assert await rows(cache, "SELECT * FROM device_history") == []


async def test_partial_line_held_until_complete(tailer, cache, fake_dhcp):
    log = log_file(tailer)
    log.write_text(PREAMBLE, encoding="cp1252")
    await tailer._poll_once()

    fake_dhcp.leases_by_ip["10.1.0.20"] = make_lease("10.1.0.20", "10.1.0.0")
    full = event_line("10.1.0.20")
    with log.open("a", encoding="cp1252") as f:
        f.write(full[:20])
    await tailer._poll_once()
    assert await rows(cache, "SELECT * FROM leases") == []
    assert fake_dhcp.batch_calls == []

    with log.open("a", encoding="cp1252") as f:
        f.write(full[20:])
    await tailer._poll_once()
    assert len(await rows(cache, "SELECT * FROM leases")) == 1


async def test_midnight_rotation_drains_old_file_first(tailer, cache, fake_dhcp, monkeypatch):
    mon = log_file(tailer, "DhcpSrvLog-Mon.log")
    mon.write_text(PREAMBLE, encoding="cp1252")
    await tailer._poll_once()

    # Just before midnight an event lands in Mon; just after, one in Tue.
    fake_dhcp.leases_by_ip["10.1.0.20"] = make_lease("10.1.0.20", "10.1.0.0")
    fake_dhcp.leases_by_ip["10.1.0.21"] = make_lease(
        "10.1.0.21", "10.1.0.0", mac="AA-BB-CC-DD-EE-02"
    )
    with mon.open("a", encoding="cp1252") as f:
        f.write(event_line("10.1.0.20", time="23:59:59"))
    tue = log_file(tailer, "DhcpSrvLog-Tue.log")
    tue.write_text(
        PREAMBLE + event_line("10.1.0.21", mac="AABBCCDDEE02", time="00:00:05"),
        encoding="cp1252",
    )
    monkeypatch.setattr(tailer_mod, "_today_log_name", lambda: "DhcpSrvLog-Tue.log")
    await tailer._poll_once()

    ips = {l["IPAddress"] for l in await rows(cache, "SELECT * FROM leases")}
    assert ips == {"10.1.0.20", "10.1.0.21"}
    assert (await cache.get_tail_position())[0] == "DhcpSrvLog-Tue.log"


async def test_truncated_file_reparsed_from_start(tailer, cache, fake_dhcp):
    log = log_file(tailer)
    log.write_text(PREAMBLE + event_line("10.1.0.20") * 5, encoding="cp1252")
    await tailer._poll_once()  # EOF of the long file

    # DHCP reused the weekday file: shorter content, fresh event
    fake_dhcp.leases_by_ip["10.1.0.22"] = make_lease(
        "10.1.0.22", "10.1.0.0", mac="AA-BB-CC-DD-EE-03"
    )
    log.write_text(event_line("10.1.0.22", mac="AABBCCDDEE03"), encoding="cp1252")
    await tailer._poll_once()

    assert [l["IPAddress"] for l in await rows(cache, "SELECT * FROM leases")] == ["10.1.0.22"]


async def test_resume_from_saved_offset(tailer, cache, fake_dhcp, tmp_path):
    log = log_file(tailer)
    log.write_text(PREAMBLE, encoding="cp1252")
    offset_after_preamble = log.stat().st_size
    await cache.set_tail_position("DhcpSrvLog-Mon.log", offset_after_preamble)

    fake_dhcp.leases_by_ip["10.1.0.20"] = make_lease("10.1.0.20", "10.1.0.0")
    with log.open("a", encoding="cp1252") as f:
        f.write(event_line("10.1.0.20"))

    # Fresh tailer (fresh process): resumes from the saved offset and
    # picks up the event written "while it was down" — no EOF skip.
    await tailer._poll_once()
    assert len(await rows(cache, "SELECT * FROM leases")) == 1


async def test_first_start_seeks_eof(tailer, cache, fake_dhcp):
    log = log_file(tailer)
    log.write_text(PREAMBLE + event_line("10.1.0.20"), encoding="cp1252")
    fake_dhcp.leases_by_ip["10.1.0.20"] = make_lease("10.1.0.20", "10.1.0.0")

    # No saved position: backlog is skipped (startup sync covers it)
    await tailer._poll_once()
    assert fake_dhcp.batch_calls == []
    assert await rows(cache, "SELECT * FROM leases") == []


async def test_failed_flush_requeues_batch(tailer, cache, fake_dhcp, monkeypatch):
    log = log_file(tailer)
    log.write_text(PREAMBLE, encoding="cp1252")
    await tailer._poll_once()

    async def boom(ips):
        raise RuntimeError("powershell down")

    monkeypatch.setattr(fake_dhcp, "get_leases_by_ips", boom)
    with log.open("a", encoding="cp1252") as f:
        f.write(event_line("10.1.0.20"))
    with pytest.raises(RuntimeError):
        await tailer._poll_once()
    assert "10.1.0.20" in tailer._pending  # requeued for the retry


async def test_resolve_target_reports_disabled(tailer, fake_dhcp):
    fake_dhcp.audit_settings["Enable"] = False
    assert await tailer._resolve_target() is False
    status = tailer.get_status()
    assert status["tailer_state"] == "disabled"
    assert "Set-DhcpServerAuditLog" in status["tailer_detail"]
    assert not tailer.healthy


async def test_resolve_target_autoenable(tailer, fake_dhcp, monkeypatch):
    monkeypatch.setattr(settings, "audit_log_autoenable", True)
    fake_dhcp.audit_settings["Enable"] = False
    assert await tailer._resolve_target() is True
    assert fake_dhcp.audit_enabled_calls == 1
