from datetime import timedelta, timezone
from pathlib import Path

from agent.services.audit_parser import (
    LEASE_AFFECTING_IDS,
    parse_line,
)

FIXTURES = Path(__file__).parent / "fixtures"
UTC = timezone.utc
CENTRAL = timezone(timedelta(hours=-5))  # CDT, the server's summer offset


def test_assign_line():
    event = parse_line(
        "10,08/11/26,07:32:15,Assign,10.20.30.40,LAPTOP-4432.example.com,"
        "AABBCCDDEEFF,,1234567,0,,,,0x4D53465420352E30,MSFT 5.0,,,,0",
        tz=UTC,
    )
    assert event is not None
    assert event.event_id == 10
    assert event.ip == "10.20.30.40"
    assert event.hostname == "LAPTOP-4432.example.com"
    assert event.mac_raw == "AABBCCDDEEFF"
    assert event.timestamp_utc == "2026-08-11T07:32:15+00:00"
    assert event.lease_affecting
    assert event.history_relevant


def test_local_to_utc_conversion():
    event = parse_line(
        "11,08/11/26,19:00:00,Renew,10.20.30.41,h,001122334455,,1,0,,,,,,,,,0",
        tz=CENTRAL,
    )
    assert event.timestamp_utc == "2026-08-12T00:00:00+00:00"


def test_release_without_mac_not_history_relevant():
    event = parse_line(
        "13,08/11/26,08:05:00,Conflict,10.20.30.99,,,,0,6,,,,,,,,,0", tz=UTC
    )
    assert event.lease_affecting
    assert not event.history_relevant
    assert event.hostname is None
    assert event.mac_raw is None


def test_dns_and_service_events_not_lease_affecting():
    dns = parse_line(
        "32,08/11/26,07:35:04,DNS Update Successful,10.20.30.41,h,,,0,6,,,,,,,,,0",
        tz=UTC,
    )
    assert dns is not None and not dns.lease_affecting
    started = parse_line("00,08/10/26,23:59:58,Started,,,,,0,6,,,,,,,,,0", tz=UTC)
    assert started is not None and not started.lease_affecting


def test_cleanup_stats_description_with_no_ip():
    event = parse_line(
        "25,08/11/26,00:00:04,0 leases expired and 0 leases deleted,,,,,0,6,,,,,,,,,0",
        tz=UTC,
    )
    assert event is not None
    assert event.ip is None
    assert not event.lease_affecting


def test_comma_in_description_realigns_ip():
    event = parse_line(
        "16,08/11/26,08:15:44,Deleted, by admin,10.20.30.55,host,AABBCCDDEEFF,,0,6,,,,,,,,,0",
        tz=UTC,
    )
    assert event.event_id == 16
    assert event.description == "Deleted, by admin"
    assert event.ip == "10.20.30.55"
    assert event.hostname == "host"
    assert event.mac_raw == "AABBCCDDEEFF"


def test_header_preamble_blank_and_malformed_lines_skipped():
    assert parse_line("") is None
    assert parse_line("\t\tMicrosoft DHCP Service Activity Log") is None
    assert parse_line("10\tA new IP address was leased to a client.") is None
    assert parse_line(
        "ID,Date,Time,Description,IP Address,Host Name,MAC Address,User Name,"
        " TransactionID, QResult,Probationtime, CorrelationID,Dhcid,"
        "VendorClass(Hex),VendorClass(ASCII),UserClass(Hex),UserClass(ASCII),"
        "RelayAgentInformation,DnsRegError."
    ) is None
    assert parse_line("QResult: 0: NoQuarantine, 1:Quarantine, 2:Drop Packet") is None
    # Garbage date
    assert parse_line("10,notadate,07:32:15,Assign,10.0.0.1,h,m,,1,0,,,,,,,,,0") is None


def test_short_line_older_server_format():
    # Pre-2012 logs have only the first 8-ish columns
    event = parse_line("11,08/11/26,08:22:19,Renew,10.20.30.42,,74D435AA00FF,", tz=UTC)
    assert event is not None
    assert event.ip == "10.20.30.42"
    assert event.mac_raw == "74D435AA00FF"


def test_fixture_file_end_to_end():
    lines = (FIXTURES / "DhcpSrvLog-Mon.log").read_text(encoding="cp1252").splitlines()
    events = [e for e in (parse_line(l, tz=UTC) for l in lines) if e]
    # Every data row parses; preamble contributes nothing
    ids = [e.event_id for e in events]
    assert ids == [0, 24, 25, 10, 11, 30, 32, 12, 13, 17, 18, 16, 20, 11, 15]

    affecting = [e for e in events if e.lease_affecting]
    assert {e.ip for e in affecting} == {
        "10.20.30.40",  # assign + release
        "10.20.30.41",
        "10.20.30.99",
        "10.20.31.7",
        "10.20.31.8",
        "10.20.30.55",
        "10.20.32.10",
        "10.20.30.42",
    }
    history = [e for e in events if e.history_relevant]
    assert len(history) == 4  # two renews, one assign, one BOOTP assign


def test_lease_affecting_requires_ip():
    # An affecting ID with an empty IP column must not trigger a refresh
    event = parse_line("12,08/11/26,08:01:30,Release,,,,,3456789,0,,,,,,,,,0", tz=UTC)
    assert event is not None
    assert not event.lease_affecting


def test_policy_table_contents():
    assert LEASE_AFFECTING_IDS == {10, 11, 12, 13, 16, 17, 18, 20, 21, 23}
