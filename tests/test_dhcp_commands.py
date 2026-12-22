import pytest

from agent.services.dhcp import DHCPService


@pytest.fixture
def captured(monkeypatch):
    """DHCPService whose _run_ps records the command and returns a canned
    response instead of spawning PowerShell."""
    service = DHCPService()
    calls = []

    async def fake_run_ps(command, semaphore=None):
        calls.append(command)
        return fake_run_ps.response

    fake_run_ps.response = []
    monkeypatch.setattr(service, "_run_ps", fake_run_ps)
    service._calls = calls
    service._fake = fake_run_ps
    return service


async def test_get_leases_by_ips_batches_into_one_call(captured):
    captured._fake.response = [
        {
            "IPAddress": "10.1.0.20",
            "ScopeId": "10.1.0.0",
            "ClientId": "aa-bb-cc-dd-ee-01",
            "LeaseExpiryTime": "/Date(1786600000000)/",
        }
    ]
    result = await captured.get_leases_by_ips(["10.1.0.20", "10.1.0.21"])
    assert len(captured._calls) == 1
    cmd = captured._calls[0]
    assert "@('10.1.0.20','10.1.0.21')" in cmd
    assert "Get-DhcpServerv4Lease -IPAddress $ip -ErrorAction Stop" in cmd
    # Per-IP errors are caught in PowerShell and returned as data — an
    # error reaching -Command's final pipeline exits rc=1 even under
    # SilentlyContinue, which used to fail the whole batch whenever a
    # requested IP had just been released.
    assert "catch { [pscustomobject]@{ ErrorIP = $ip;" in cmd
    assert cmd.startswith("$r = foreach")
    # WCF date normalized to ISO
    assert result[0]["LeaseExpiryTime"].startswith("2026-")


async def test_get_leases_by_ips_treats_not_found_as_absent(captured):
    captured._fake.response = [
        {
            "IPAddress": "10.1.0.20",
            "ScopeId": "10.1.0.0",
            "ClientId": "aa-bb-cc-dd-ee-01",
            "LeaseExpiryTime": "2026-08-29T10:00:00",
        },
        {
            "ErrorIP": "10.1.0.21",
            "ErrorId": "WIN32 20013,Get-DhcpServerv4Lease",
            "ErrorCategory": "NotSpecified",
            "ErrorMessage": "Failed to get lease for IP address 10.1.0.21.",
        },
    ]
    result = await captured.get_leases_by_ips(["10.1.0.20", "10.1.0.21"])
    # The errored IP is simply absent — the caller deletes it from cache
    assert [r["IPAddress"] for r in result] == ["10.1.0.20"]


async def test_get_leases_by_ips_raises_on_infra_errors(captured):
    from agent.services.dhcp import PowerShellError

    for error in [
        {"ErrorCategory": "ConnectionError", "ErrorMessage": "x"},
        {"ErrorCategory": "NotSpecified", "ErrorMessage": "The RPC server is unavailable."},
        {"ErrorCategory": "NotSpecified", "ErrorMessage": "Access is denied."},
        {"ErrorId": "CommandNotFoundException", "ErrorCategory": "ObjectNotFound",
         "ErrorMessage": "The term 'Get-DhcpServerv4Lease' is not recognized."},
    ]:
        captured._fake.response = [{"ErrorIP": "10.1.0.21", **error}]
        with pytest.raises(PowerShellError):
            await captured.get_leases_by_ips(["10.1.0.21"])


async def test_get_leases_by_ips_empty_list_skips_powershell(captured):
    assert await captured.get_leases_by_ips([]) == []
    assert captured._calls == []


async def test_get_leases_by_ips_rejects_injection(captured):
    with pytest.raises(ValueError):
        await captured.get_leases_by_ips(["10.1.0.20", "10.0.0.1; Remove-Item"])
    assert captured._calls == []


async def test_get_audit_log_settings(captured):
    captured._fake.response = [
        {"Path": "C:\\Windows\\system32\\dhcp", "Enable": True, "MaxMBFileSize": 70}
    ]
    settings = await captured.get_audit_log_settings()
    assert settings["Enable"] is True
    assert "Get-DhcpServerAuditLog" in captured._calls[0]


async def test_replicate_scope_only_replicates_failover_scopes(captured):
    captured._fake.response = [{"Replicated": True, "LookupError": None}]
    assert await captured.replicate_scope("10.1.0.0") is True
    cmd = captured._calls[0]
    assert "Get-DhcpServerv4Failover -ErrorAction Stop" in cmd
    assert "$_.ScopeId.IPAddressToString -contains '10.1.0.0'" in cmd
    assert "if ($inFailover) { Invoke-DhcpServerv4FailoverReplication -ScopeId 10.1.0.0 -Force" in cmd
    # The status object is the last statement, so it's what ConvertTo-Json sees
    assert cmd.endswith("[pscustomobject]@{ Replicated = $inFailover; LookupError = $lookupError }")


async def test_replicate_scope_reports_no_partner(captured):
    captured._fake.response = [{"Replicated": False, "LookupError": None}]
    assert await captured.replicate_scope("10.1.0.0") is False


async def test_replicate_scope_lookup_error_is_not_fatal(captured, caplog):
    captured._fake.response = [{"Replicated": False, "LookupError": "RPC server unavailable"}]
    assert await captured.replicate_scope("10.1.0.0") is False
    assert "RPC server unavailable" in caplog.text


async def test_replicate_scope_validates_scope(captured):
    with pytest.raises(ValueError):
        await captured.replicate_scope("10.1.0.0'; Remove-Item C:\\")
