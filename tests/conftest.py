import pytest

from agent.services.cache import CacheService


def make_lease(ip, scope, mac="AA-BB-CC-DD-EE-01", host="host1", state="Active"):
    return {
        "IPAddress": ip,
        "ScopeId": scope,
        "ClientId": mac,
        "HostName": host,
        "AddressState": state,
        "LeaseExpiryTime": "2026-08-12T10:00:00+00:00",
        "ClientType": "Dhcp",
        "Description": None,
        "DnsRR": None,
        "DnsRegistration": None,
        "ServerIP": "10.0.0.2",
    }


def make_scope(scope_id, name="Scope"):
    return {
        "ScopeId": scope_id,
        "Name": name,
        "Description": None,
        "SubnetMask": "255.255.255.0",
        "StartRange": scope_id.rsplit(".", 1)[0] + ".10",
        "EndRange": scope_id.rsplit(".", 1)[0] + ".250",
        "State": "Active",
        "LeaseDuration": "8.00:00:00",
        "Type": "Dhcp",
        "SuperscopeName": None,
    }


def make_stat(scope_id, in_use=5):
    return {
        "ScopeId": scope_id,
        "AddressesFree": 100 - in_use,
        "AddressesInUse": in_use,
        "ReservedAddress": 0,
        "PendingOffers": 0,
        "PercentageInUse": float(in_use),
    }


class FakeDhcpService:
    """Programmable stand-in for dhcp_service in cache tests.

    Values are either lists (returned as-is) or Exception instances
    (raised), keyed the same way the real service is called.
    """

    def __init__(self):
        self.scopes = []
        self.stats = []
        self.leases = {}          # scope_id -> list | Exception
        self.reservations = {}    # scope_id -> list | Exception
        self.options = {}         # scope_id -> list | Exception
        self.leases_by_ip = {}    # ip -> lease dict (present = has a lease)
        self.audit_settings = {"Path": "", "Enable": True, "MaxMBFileSize": 70}
        self.audit_enabled_calls = 0
        self.batch_calls = []     # recorded get_leases_by_ips arguments

    @staticmethod
    def _resolve(value):
        if isinstance(value, Exception):
            raise value
        return list(value)

    async def get_scopes(self):
        return self._resolve(self.scopes)

    async def get_scope_statistics(self):
        return self._resolve(self.stats)

    async def get_leases(self, scope_id):
        return self._resolve(self.leases.get(scope_id, []))

    async def get_reservations(self, scope_id):
        return self._resolve(self.reservations.get(scope_id, []))

    async def get_scope_options(self, scope_id):
        return self._resolve(self.options.get(scope_id, []))

    async def get_leases_by_ips(self, ips):
        self.batch_calls.append(list(ips))
        return [self.leases_by_ip[ip] for ip in ips if ip in self.leases_by_ip]

    async def get_audit_log_settings(self):
        return dict(self.audit_settings)

    async def enable_audit_log(self):
        self.audit_enabled_calls += 1
        self.audit_settings["Enable"] = True


@pytest.fixture
def fake_dhcp(monkeypatch):
    fake = FakeDhcpService()
    monkeypatch.setattr("agent.services.cache.dhcp_service", fake)
    return fake


@pytest.fixture
async def cache(tmp_path, fake_dhcp):
    service = CacheService(str(tmp_path / "test_cache.db"))
    await service.init()
    yield service
    await service.close()
