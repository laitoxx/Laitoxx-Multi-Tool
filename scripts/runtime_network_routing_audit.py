import asyncio
import contextlib
import io
import json
import socket
import socketserver
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import requests
from requests.adapters import BaseAdapter

from laitoxx.core.settings import network_manager as manager
from laitoxx.core.settings.network_context import network_scope
from laitoxx.core.settings.network_policy import RoutingPolicy


def config(port=8080, kind="http", **routing):
    return {"enabled": True, "host": "127.0.0.1", "port": str(port), "type": kind,
            "routing": {"bypass_defaults": False, **routing}}


def rules():
    policy = RoutingPolicy()
    assert not policy.decide("example.ru").proxy and policy.decide("example.ru.evil.org").proxy
    assert not policy.decide("77.88.55.55", addresses=("77.88.55.55",)).proxy
    assert not policy.decide("114.114.114.114", addresses=("114.114.114.114",)).proxy
    assert not policy.decide("2a02:6b8::1", addresses=("2a02:6b8::1",)).proxy
    assert policy.decide("8.8.8.8", addresses=("8.8.8.8",)).proxy
    assert policy.decide("mixed.example", addresses=("77.88.55.55", "8.8.8.8")).proxy
    policy = RoutingPolicy({"proxy_domains": [".ru"], "direct_domains": ["example.ru"],
                            "plugins": {"direct_domains": ["example.ru"]}})
    assert policy.decide("example.ru").proxy
    assert not policy.decide("example.ru", "plugin").proxy
    assert RoutingPolicy({"bypass_defaults": False}).decide("example.ru").proxy
    assert RoutingPolicy({"proxy_networks": ["77.88.0.0/16"]}).decide("77.88.55.55", addresses=("77.88.55.55",)).proxy
    print("PASS domain boundaries, forced rules, plugin overrides, IPv4/IPv6 and default country allocations")


class Adapter(BaseAdapter):
    def __init__(self):
        self.seen = []

    def close(self):
        pass

    def send(self, request, **kwargs):
        self.seen.append((request.url, kwargs["proxies"], request.headers.get("Authorization"), request.headers.get("Proxy-Authorization")))
        response = requests.Response()
        response.url, response.request, response.raw = request.url, request, io.BytesIO(b"ok")
        response._content = b"ok"
        response.status_code = 302 if len(self.seen) == 1 else 200
        if response.status_code == 302:
            response.headers["Location"] = "http://direct.invalid/end"
        return response


def redirects_and_existing_sessions():
    session = requests.Session()
    adapter = Adapter()
    session.mount("http://", adapter)
    manager.NetworkManager.apply({**config(direct_domains=["direct.invalid"]), "username": "proxy-user", "password": "proxy-secret"})
    session.get("http://proxy.invalid/start", headers={"Authorization": "Bearer private"}, proxies={"http": ""})
    assert adapter.seen[0][1]["http"].startswith("http://proxy-user:proxy-secret@127.0.0.1")
    assert adapter.seen[1][1] == {} and adapter.seen[1][2] is None
    assert all(item[3] is None for item in adapter.seen)
    manager.NetworkManager.apply(config(proxy_domains=["direct.invalid"]))
    session.get("http://direct.invalid/end")
    assert adapter.seen[-1][1]
    with network_scope("plugin"):
        manager.NetworkManager.apply(config(plugins={"mode": "direct"}))
        session.get("http://plugin.invalid/end")
        assert adapter.seen[-1][1] == {}
    with contextlib.suppress(OSError):
        socket.getaddrinfo("unmanaged.invalid", 80)
        raise AssertionError("Unmanaged DNS escaped the guard")
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        udp.sendto(b"query", ("8.8.8.8", 53))
        raise AssertionError("Unmanaged UDP escaped the guard")
    session.close()
    manager.NetworkManager.apply({"enabled": False})
    print("PASS redirects, credential stripping, pre-existing sessions, caller proxy override rejection and DNS/UDP guards")


class HTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        self.server.paths.append((self.path, self.headers.get("Authorization")))
        if self.path.endswith("/redirect"):
            self.send_response(302)
            self.send_header("Location", self.server.redirect)
            self.end_headers()
            return
        data = json.dumps({"route": self.server.label}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_CONNECT(self):
        self.server.paths.append((self.path, None))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.rfile.read(4).upper())
        self.wfile.flush()


class SocksHandler(socketserver.StreamRequestHandler):
    def handle(self):
        version, count = self.rfile.read(2)
        assert version == 5
        self.rfile.read(count)
        self.wfile.write(b"\x05\x00")
        self.wfile.flush()
        version, command, _, kind = self.rfile.read(4)
        assert version == 5 and command == 1
        if kind == 3:
            address = self.rfile.read(self.rfile.read(1)[0]).decode()
        else:
            address = socket.inet_ntop(socket.AF_INET if kind == 1 else socket.AF_INET6, self.rfile.read(4 if kind == 1 else 16))
        self.rfile.read(2)
        self.server.destinations.append(address)
        self.wfile.write(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x50")
        self.wfile.flush()
        line = self.rfile.readline()
        if line.startswith(b"GET"):
            while self.rfile.readline().strip():
                pass
            body = b'{"route":"socks"}'
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 17\r\nConnection: close\r\n\r\n" + body)
            self.wfile.flush()


def serve(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


async def asynchronous_client(proxy, direct_port):
    async with manager.make_aiohttp_session(headers={"Authorization": "Bearer secret"}) as session:
        async with session.get("http://destination.invalid/") as response:
            assert (await response.json())["route"] == proxy
        if proxy == "http":
            async with session.get("http://destination.invalid/redirect") as response:
                assert (await response.json())["route"] == "direct"
                assert len(response.history) == 1
        async with session.get(f"http://direct.invalid:{direct_port}/") as response:
            assert (await response.json())["route"] == "direct"


def real_transports():
    direct = serve(ThreadingHTTPServer(("127.0.0.1", 0), HTTPHandler))
    proxy = serve(ThreadingHTTPServer(("127.0.0.1", 0), HTTPHandler))
    socks = serve(socketserver.ThreadingTCPServer(("127.0.0.1", 0), SocksHandler))
    direct.label, proxy.label = "direct", "http"
    direct.paths, proxy.paths, socks.destinations = [], [], []
    proxy.redirect = f"http://direct.invalid:{direct.server_port}/end"
    original = manager._originals["getaddrinfo"]
    local_queries = []

    def resolve(host, port, *args, **kwargs):
        local_queries.append(host)
        if host in ("direct.invalid", b"direct.invalid"):
            host = "127.0.0.1"
        return original(host, port, *args, **kwargs)

    try:
        with patch.dict(manager._originals, getaddrinfo=resolve):
            for kind, port, label in (("http", proxy.server_port, "http"), ("socks5", socks.server_address[1], "socks")):
                manager.NetworkManager.apply(config(port, kind, direct_domains=["direct.invalid"]))
                with manager.new_session() as session:
                    assert session.get("http://destination.invalid/", timeout=3).json()["route"] == label
                    assert session.get(f"http://direct.invalid:{direct.server_port}/", timeout=3).json()["route"] == "direct"
                with manager.make_httpx_client() as client:
                    assert client.get("http://destination.invalid/").json()["route"] == label
                asyncio.run(asynchronous_client(label, direct.server_port))
            assert "destination.invalid" not in local_queries
            assert socks.destinations == ["destination.invalid"] * 3
            assert all(auth is None for path, auth in direct.paths if path == "/end")
            manager.NetworkManager.apply(config(proxy.server_port))
            with manager.create_connection(("destination.invalid", 443), timeout=3) as tunnel:
                tunnel.sendall(b"ping")
                assert tunnel.recv(4) == b"PING"
    finally:
        manager.NetworkManager.apply({"enabled": False})
        for server in (direct, proxy, socks):
            server.shutdown()
            server.server_close()
    print("PASS live local HTTP/SOCKS transports for requests, HTTPX and asyncio, redirects and HTTP CONNECT")


def protected_routes():
    from laitoxx.core.settings.network_context import connection_scope
    from laitoxx.core.settings.network_dns import clear_dns_cache

    manager.NetworkManager.apply(config(direct_domains=["example.ru"], plugins={"proxy_networks": ["203.0.113.0/24"]}))
    with patch("laitoxx.core.settings.network_dns.query_doh", return_value={"Status": 0, "Answer": [{"type": 1, "data": "203.0.113.10", "TTL": 60}]}) as query:
        assert manager.route("https://example.ru", scope="plugin").proxy
        assert manager.route("https://example.ru", scope="plugin").proxy
        assert query.call_count == 2
        assert all(call.kwargs["force_proxy"] for call in query.call_args_list)
    manager.NetworkManager.apply(config(direct_networks=["127.0.0.0/8"]))
    with patch("laitoxx.core.settings.network_dns.query_doh", return_value={"Status": 0, "Answer": [{"type": 1, "data": "127.0.0.2"}]}):
        selected = manager.route("https://pinned.invalid")
        assert not selected.proxy
        with connection_scope("pinned.invalid", selected.addresses, direct=True):
            assert socket.getaddrinfo("pinned.invalid", 443)[0][4][0] == "127.0.0.2"
    clear_dns_cache()
    with patch("laitoxx.core.settings.network_dns.query_doh", side_effect=OSError("unavailable")):
        assert manager.route("https://pinned.invalid").proxy
    manager.NetworkManager.apply({**config(), "host": "proxy.invalid"})
    row = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("198.51.100.4", 8080))
    with patch.dict(manager._originals, getaddrinfo=lambda *_args, **_kwargs: [row]):
        socket.getaddrinfo(b"proxy.invalid", 8080)
    assert manager.NetworkManager.status()["proxy_addresses"] == ("198.51.100.4",)
    manager.NetworkManager.apply({"enabled": False})
    print("PASS protected DNS caching, CIDR priority, pinned direct DNS and failed-resolution proxy retention")


def unavailable_proxy():
    import aiohttp
    import httpx

    direct = serve(ThreadingHTTPServer(("127.0.0.1", 0), HTTPHandler))
    direct.label, direct.paths = "direct", []
    endpoint = f"http://127.0.0.1:{direct.server_port}/"

    async def check_async():
        async with manager.make_aiohttp_session() as client:
            try:
                async with client.get(endpoint, timeout=aiohttp.ClientTimeout(total=1)):
                    raise AssertionError("Async request bypassed the failed proxy")
            except (aiohttp.ClientError, TimeoutError):
                pass

    try:
        with socket.socket() as closed_proxy:
            closed_proxy.bind(("127.0.0.1", 0))
            manager.NetworkManager.apply(config(closed_proxy.getsockname()[1], proxy_networks=["127.0.0.0/8"]))
            with manager.new_session() as client:
                try:
                    client.get(endpoint, timeout=1)
                    raise AssertionError("Requests bypassed the failed proxy")
                except requests.RequestException:
                    pass
            with manager.make_httpx_client(timeout=1) as client:
                try:
                    client.get(endpoint)
                    raise AssertionError("HTTPX bypassed the failed proxy")
                except httpx.RequestError:
                    pass
            asyncio.run(check_async())
            assert not direct.paths
    finally:
        manager.NetworkManager.apply({"enabled": False})
        direct.shutdown()
        direct.server_close()
    print("PASS unavailable proxies never fall back to a reachable direct target")


def main():
    try:
        rules()
        redirects_and_existing_sessions()
        real_transports()
        protected_routes()
        unavailable_proxy()
    finally:
        manager.NetworkManager.apply({"enabled": False})
    print("network routing runtime audit passed")


if __name__ == "__main__":
    main()
