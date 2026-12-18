from __future__ import annotations

import pytest

from laitoxx.app.plugins import net_guard
from laitoxx.app.plugins.limits import PluginPermissions
from laitoxx.app.plugins.net_guard import PluginNetworkDenied, check_destination

OPEN = PluginPermissions()


@pytest.fixture
def resolver(monkeypatch):
    table: dict[str, tuple[str, ...]] = {}

    def lookup(host):
        if host not in table:
            raise AssertionError(f"unexpected DNS lookup for {host}")
        return table[host]

    monkeypatch.setattr(net_guard, "_addresses", lookup)
    return table


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.org/file",
        "file:///etc/passwd",
        "gopher://example.org/",
        "https://user:secret@example.org/",
        "https:///path-only",
        "https://example.org:99999/",
    ],
)
def test_malformed_or_unsupported_urls_are_denied(resolver, url):
    with pytest.raises(PluginNetworkDenied):
        check_destination(url, OPEN)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://printer.local/",
        "http://router.home.arpa/",
        "http://intranet/",
        "http://metadata.google.internal/computeMetadata/v1/",
    ],
)
def test_local_names_are_denied_without_dns(resolver, url):
    with pytest.raises(PluginNetworkDenied, match="local host names"):
        check_destination(url, OPEN)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://10.1.2.3/",
        "http://192.168.0.10/",
        "http://169.254.169.254/latest/meta-data/",
        "http://0.0.0.0/",
        "http://224.0.0.1/",
        "http://[::1]/",
        "http://[fe80::1]/",
        "http://[::ffff:127.0.0.1]/",
    ],
)
def test_non_public_literals_are_denied(resolver, url):
    with pytest.raises(PluginNetworkDenied, match="non-public"):
        check_destination(url, OPEN)


def test_public_literal_is_allowed_without_dns(resolver):
    assert check_destination("https://8.8.8.8/dns-query", OPEN) == "8.8.8.8"


def test_host_is_normalized(resolver):
    resolver["example.org"] = ("93.184.215.14",)
    assert check_destination("https://EXAMPLE.org./path", OPEN) == "example.org"


def test_names_resolving_to_private_addresses_are_denied(resolver):
    resolver["rebind.example"] = ("93.184.215.14", "10.0.0.5")
    with pytest.raises(PluginNetworkDenied, match="10.0.0.5"):
        check_destination("https://rebind.example/", OPEN)


def test_allowlist_is_enforced_before_resolution(resolver):
    permissions = PluginPermissions(hosts=("api.example.org",))
    resolver["api.example.org"] = ("93.184.215.14",)
    assert check_destination("https://api.example.org/v1", permissions) == "api.example.org"
    with pytest.raises(PluginNetworkDenied, match="does not permit"):
        check_destination("https://other.example.org/", permissions)


def test_disabled_network_denies_public_hosts(resolver):
    with pytest.raises(PluginNetworkDenied):
        check_destination("https://8.8.8.8/", PluginPermissions(network=False))


def test_local_network_permission_allows_private_targets(resolver):
    permissions = PluginPermissions(local_network=True)
    assert check_destination("http://localhost:8080/", permissions) == "localhost"
    assert check_destination("http://10.0.0.5/", permissions) == "10.0.0.5"
