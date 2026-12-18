from __future__ import annotations

import json
import socket
import threading

import pytest
import requests
from urllib3.util import connection as urllib3_connection

from laitoxx.app.plugins import net_guard
from laitoxx.app.plugins.limits import PluginPermissions
from laitoxx.app.plugins.net_guard import PluginNetworkDenied, resolve_destination
from laitoxx.app.plugins.net_pinning import pin_session, pinned

PUBLIC = "93.184.215.14"
PRIVATE = "127.0.0.1"
HOST = "rebind.example"
OPEN = PluginPermissions()


@pytest.fixture
def rebinding_dns(monkeypatch):
    real = socket.getaddrinfo
    answers = [PUBLIC]
    lookups: list[str] = []

    def getaddrinfo(host, port, *args, **kwargs):
        if host != HOST:
            return real(host, port, *args, **kwargs)
        lookups.append(host)
        # I answer with a public address once and with a loopback address afterwards, like a rebinding server.
        address = answers.pop(0) if answers else PRIVATE
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (address, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    return lookups


@pytest.fixture
def connects(monkeypatch):
    attempts: list[str] = []

    def connect(sock, address):
        attempts.append(address[0])
        raise ConnectionRefusedError("connection blocked by the test")

    monkeypatch.setattr(socket.socket, "connect", connect)
    return attempts


def _plugin_session():
    return pin_session(requests.Session())


def test_validated_addresses_are_returned(rebinding_dns):
    destination = resolve_destination(f"https://{HOST}/", OPEN)
    assert destination.host == HOST
    assert destination.addresses == (PUBLIC,)


def test_unpinned_session_would_reach_the_rebound_address(rebinding_dns, connects):
    resolve_destination(f"http://{HOST}/", OPEN)
    with pytest.raises(requests.ConnectionError):
        requests.Session().get(f"http://{HOST}/", timeout=2)
    assert connects == [PRIVATE]


def test_pinned_session_never_reaches_the_rebound_address(rebinding_dns, connects):
    destination = resolve_destination(f"http://{HOST}/", OPEN)
    session = _plugin_session()
    with pinned(destination.host, destination.addresses), pytest.raises(requests.ConnectionError):
        session.get(f"http://{HOST}/", timeout=2)
    assert connects == [PUBLIC]
    assert rebinding_dns == [HOST]


def test_every_validated_address_is_tried_in_order(connects):
    session = _plugin_session()
    with pinned(HOST, (PUBLIC, "8.8.8.8")), pytest.raises(requests.ConnectionError):
        session.get(f"http://{HOST}/", timeout=2)
    assert connects == [PUBLIC, "8.8.8.8"]


def test_connection_without_validation_is_refused(connects):
    with pytest.raises(requests.ConnectionError, match="no validated destination"):
        _plugin_session().get(f"http://{HOST}/", timeout=2)
    assert connects == []


def test_connection_to_another_host_than_validated_is_refused(connects):
    with pinned("other.example", (PUBLIC,)), pytest.raises(requests.ConnectionError, match="does not match"):
        _plugin_session().get(f"http://{HOST}/", timeout=2)
    assert connects == []


def test_tls_keeps_the_original_hostname_for_sni(monkeypatch):
    targets: list[str] = []
    hello = bytearray()

    def create_connection(address, *args, **kwargs):
        targets.append(address[0])
        client, server = socket.socketpair()

        def read_client_hello():
            server.settimeout(5)
            try:
                hello.extend(server.recv(65536))
            finally:
                server.close()

        threading.Thread(target=read_client_hello, daemon=True).start()
        return client

    monkeypatch.setattr(urllib3_connection, "create_connection", create_connection)
    with pinned(HOST, (PUBLIC,)), pytest.raises(requests.exceptions.RequestException):
        _plugin_session().get(f"https://{HOST}/", timeout=5)
    assert targets == [PUBLIC]
    assert HOST.encode() in bytes(hello)


def test_unresolvable_host_is_denied(monkeypatch):
    monkeypatch.setattr(net_guard, "_addresses", lambda host: ())
    with pytest.raises(PluginNetworkDenied, match="did not resolve"):
        resolve_destination(f"https://{HOST}/", OPEN)


def test_proxy_routing_is_not_pinned(monkeypatch):
    monkeypatch.setattr(net_guard, "_proxy_active", lambda: True)
    monkeypatch.setattr(net_guard, "_addresses", lambda host: (PUBLIC,))
    assert resolve_destination(f"https://{HOST}/", OPEN).addresses is None
    monkeypatch.setattr(net_guard, "_addresses", lambda host: (PRIVATE,))
    with pytest.raises(PluginNetworkDenied, match="non-public"):
        resolve_destination(f"https://{HOST}/", OPEN)


def test_unpinned_destination_uses_normal_resolution(rebinding_dns, connects):
    with pinned(HOST, None), pytest.raises(requests.ConnectionError):
        _plugin_session().get(f"http://{HOST}/", timeout=2)
    assert connects == [PUBLIC]


def test_plugin_http_request_never_reaches_the_rebound_address(tmp_path, rebinding_dns, connects):
    pytest.importorskip("lupa")
    from laitoxx.app.plugins.engine import run_lua_plugin
    from laitoxx.app.plugins.limits import PluginLimits
    from laitoxx.app.plugins.packages import read_manifest

    root = tmp_path / "rebind"
    root.mkdir()
    (root / "plugin.json").write_text(json.dumps({"id": "rebind"}), encoding="utf-8")
    (root / "main.lua").write_text(
        f'return function() return host:http_request("GET", "http://{HOST}/").error end', encoding="utf-8"
    )
    meta = read_manifest(root / "plugin.json")
    result = run_lua_plugin(meta, "search", "q", None, limits=PluginLimits(wall_seconds=10))
    assert result
    assert connects == [PUBLIC]
    assert PRIVATE not in connects
