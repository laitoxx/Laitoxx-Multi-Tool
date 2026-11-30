import base64
import time
from urllib.parse import unquote, urlsplit

from .network_context import connection_scope
from .network_policy import hostname


def connect(address, timeout=10, **kwargs):
    from .network_manager import NetworkManager, _originals, route

    host, port = address[:2]
    deadline = time.monotonic() + timeout if timeout is not None else None
    selected = route(host)
    with connection_scope(hostname(host), selected.addresses, direct=not selected.proxy):
        if not selected.proxy:
            return _originals["create_connection"](address, timeout=timeout, **kwargs)
        proxy = urlsplit(NetworkManager.proxy_url())
        if proxy.scheme.startswith("socks5"):
            import socks
            return socks.create_connection(address, timeout=timeout, proxy_type=socks.SOCKS5,
                                           proxy_addr=proxy.hostname, proxy_port=proxy.port,
                                           proxy_rdns=True, proxy_username=unquote(proxy.username or ""),
                                           proxy_password=unquote(proxy.password or ""), **kwargs)
        sock = _originals["create_connection"]((proxy.hostname, proxy.port), timeout=timeout, **kwargs)
        try:
            if proxy.scheme == "https":
                from .tls import trusted_ssl_context
                sock = trusted_ssl_context().wrap_socket(sock, server_hostname=proxy.hostname)
            target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
            authorization = ""
            if proxy.username is not None:
                auth = base64.b64encode((unquote(proxy.username) + ":" + unquote(proxy.password or "")).encode()).decode()
                authorization = f"Proxy-Authorization: Basic {auth}\r\n"
            sock.sendall(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n{authorization}\r\n".encode("ascii"))
            reply = bytearray()
            while not reply.endswith(b"\r\n\r\n") and len(reply) < 16384:
                if deadline is not None:
                    sock.settimeout(max(0.001, deadline - time.monotonic()))
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Proxy tunnel negotiation timed out")
                chunk = sock.recv(1)
                if not chunk:
                    break
                reply.extend(chunk)
            if not reply.endswith(b"\r\n\r\n") or reply.split(b" ", 2)[1:2] != [b"200"]:
                raise OSError("Proxy refused the TCP tunnel")
            sock.settimeout(timeout)
            return sock
        except BaseException:
            sock.close()
            raise
