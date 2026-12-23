from __future__ import annotations

import asyncio
import contextlib
import datetime
import ipaddress
import socket
import socketserver
import ssl
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import aiohttp
import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from laitoxx.app.plugins.net_pinning import pin_session, pinned
from laitoxx.core import netcheck
from laitoxx.core.settings import network_manager as manager

THREADS = 12
ROUNDS = 6
PROXIED_HOST = "destination.invalid"


class TLSServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, context):
        super().__init__(("127.0.0.1", 0), Handler)
        self.context = context
        self.served = []

    def finish_request(self, request, client_address):
        # I hold the handshake open so handshakes of different client threads overlap reliably.
        time.sleep(0.02)
        request.settimeout(10)
        try:
            secured = self.context.wrap_socket(request, server_side=True)
        except OSError:
            return
        with secured, contextlib.suppress(OSError):
            super().finish_request(secured, client_address)

    def handle_error(self, request, client_address):
        pass


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.served.append(self.path)
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


class TunnelServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, handler, target):
        super().__init__(("127.0.0.1", 0), handler)
        self.target = target
        self.tunnels = 0

    def handle_error(self, request, client_address):
        pass


def _relay(source, sink):
    with contextlib.suppress(OSError):
        while data := source.recv(65536):
            sink.sendall(data)
    with contextlib.suppress(OSError):
        sink.shutdown(socket.SHUT_WR)


class TunnelHandler(socketserver.StreamRequestHandler):
    rbufsize = 0

    def handle(self):
        self.negotiate()
        self.server.tunnels += 1
        with socket.create_connection(self.server.target, timeout=10) as upstream:
            back = threading.Thread(target=_relay, args=(upstream, self.connection), daemon=True)
            back.start()
            _relay(self.connection, upstream)
            back.join(10)


class ConnectHandler(TunnelHandler):
    def negotiate(self):
        while self.rfile.readline().strip():
            pass
        self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")


class SocksHandler(TunnelHandler):
    def negotiate(self):
        self.rfile.read(self.rfile.read(2)[1])
        self.wfile.write(b"\x05\x00")
        kind = self.rfile.read(4)[3]
        self.rfile.read({1: 4, 4: 16}.get(kind) or self.rfile.read(1)[0])
        self.rfile.read(2)
        self.wfile.write(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x50")


@contextlib.contextmanager
def _running(server):
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def _certificate(folder, name, issuer=None):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"laitoxx-test-{name}")])
    now = datetime.datetime.now(datetime.UTC)
    names = [x509.DNSName(PROXIED_HOST), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    issuer_name, issuer_key = issuer or (subject, key)
    signed = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer_name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=2))
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .add_extension(x509.BasicConstraints(ca=issuer is None, path_length=None), critical=True)
        .sign(issuer_key, hashes.SHA256())
    )
    certfile, keyfile = folder / f"{name}.pem", folder / f"{name}.key"
    certfile.write_bytes(signed.public_bytes(serialization.Encoding.PEM))
    keyfile.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    return (certfile, keyfile), (subject, key)


def _tls_server(files):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(*files)
    return _running(TLSServer(context))


@pytest.fixture
def server(tmp_path):
    files, _ = _certificate(tmp_path, "self-signed")
    with _tls_server(files) as running:
        yield running


@pytest.fixture
def direct():
    manager.NetworkManager.apply({"enabled": False})
    yield
    manager.NetworkManager.apply({"enabled": False})


def _outcomes(request):
    barrier = threading.Barrier(THREADS)

    def worker():
        results = []
        for _ in range(ROUNDS):
            barrier.wait(60)
            try:
                results.append(request().status_code)
            except requests.exceptions.SSLError as error:
                assert "certificate" in str(error).lower()
                results.append("rejected")
        return results

    with ThreadPoolExecutor(THREADS) as pool:
        futures = [pool.submit(worker) for _ in range(THREADS)]
        return [result for future in futures for result in future.result()]


REJECTED = ["rejected"] * (THREADS * ROUNDS)


def test_threads_on_the_shared_session_never_accept_a_self_signed_certificate(server, direct):
    session = manager.get_session()
    url = f"https://127.0.0.1:{server.server_port}/"
    assert _outcomes(lambda: session.get(url, timeout=20)) == REJECTED
    assert server.served == []


@pytest.mark.parametrize(("kind", "handler"), [("http", ConnectHandler), ("socks5", SocksHandler)])
def test_threads_behind_a_proxy_never_accept_a_self_signed_certificate(server, direct, kind, handler):
    with _running(TunnelServer(handler, server.server_address)) as proxy, manager.new_session() as session:
        manager.NetworkManager.apply(
            {"enabled": True, "type": kind, "host": "127.0.0.1", "port": proxy.server_address[1]}
        )
        assert _outcomes(lambda: session.get(f"https://{PROXIED_HOST}/", timeout=20)) == REJECTED
        assert proxy.tunnels
    assert server.served == []


def test_threads_on_a_pinned_plugin_session_never_accept_a_self_signed_certificate(server, direct):
    session = pin_session(requests.Session())

    def request():
        with pinned("127.0.0.1", ("127.0.0.1",)):
            return session.get(f"https://127.0.0.1:{server.server_port}/", timeout=20)

    assert _outcomes(request) == REJECTED
    assert server.served == []


@pytest.mark.skipif(sys.platform == "win32", reason="truststore rejects private authorities on some Windows builds")
def test_threads_accept_a_certificate_from_a_trusted_authority(direct, tmp_path):
    (authority, _), issuer = _certificate(tmp_path, "authority")
    files, _ = _certificate(tmp_path, "leaf", issuer)
    with _tls_server(files) as running, manager.new_session() as session:
        url = f"https://127.0.0.1:{running.server_port}/"
        results = _outcomes(lambda: session.get(url, timeout=20, verify=str(authority)))
    assert results == [200] * (THREADS * ROUNDS)


@pytest.mark.filterwarnings("ignore::urllib3.exceptions.InsecureRequestWarning")
def test_unverified_request_does_not_weaken_verified_requests(server, direct):
    url = f"https://127.0.0.1:{server.server_port}/"
    with manager.new_session() as session:
        assert session.get(url, timeout=20, verify=False).status_code == 200
        with pytest.raises(requests.exceptions.SSLError):
            session.get(url, timeout=20)
        assert session.get(url, timeout=20, verify=False).status_code == 200
    assert len(server.served) == 2


@pytest.mark.filterwarnings("ignore::urllib3.exceptions.InsecureRequestWarning")
@pytest.mark.parametrize(("kind", "handler"), [("http", ConnectHandler), ("socks5", SocksHandler)])
def test_unverified_request_works_behind_a_proxy(server, direct, kind, handler):
    with _running(TunnelServer(handler, server.server_address)) as proxy, manager.new_session() as session:
        manager.NetworkManager.apply(
            {"enabled": True, "type": kind, "host": "127.0.0.1", "port": proxy.server_address[1]}
        )
        assert session.get(f"https://{PROXIED_HOST}/", timeout=20, verify=False).status_code == 200
        with pytest.raises(requests.exceptions.SSLError):
            session.get(f"https://{PROXIED_HOST}/", timeout=20)


def test_connection_check_reaches_https(server, direct):
    assert netcheck._ping(f"https://127.0.0.1:{server.server_port}/", None, 20)


def test_connections_of_one_pool_do_not_share_a_context(direct):
    pytest.importorskip("truststore")
    with manager.new_session() as session:
        pool = session.get_adapter("https://").poolmanager.connection_from_url("https://localhost/")
        first, second = pool._new_conn(), pool._new_conn()
    assert first.ssl_context is not None
    assert first.ssl_context is not second.ssl_context


def test_concurrent_aiohttp_requests_never_accept_a_self_signed_certificate(server, direct):
    async def scenario():
        async with manager.make_aiohttp_session() as session:

            async def request():
                async with session.get(f"https://127.0.0.1:{server.server_port}/") as response:
                    return response.status

            return await asyncio.gather(*(request() for _ in range(48)), return_exceptions=True)

    results = asyncio.run(scenario())
    assert all(isinstance(result, aiohttp.ClientConnectorCertificateError) for result in results), results
    assert server.served == []
