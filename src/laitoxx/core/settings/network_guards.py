import ipaddress
import socket

from .network_context import CONNECTION
from .network_policy import hostname


class NetworkGuards:
    def __init__(self, state, originals):
        self.state, self.originals = state, originals
        self.dns_installed = self.socket_installed = False

    def allowed_host(self, host):
        if isinstance(host, bytes):
            host = host.decode("ascii", errors="replace")
        normalized = hostname(host) if host else ""
        if not self.state["active"] or not normalized:
            return True
        if normalized == self.state.get("proxy_host") or normalized in self.state.get("proxy_addresses", ()):
            return True
        context = CONNECTION.get()
        if context and (normalized == context["host"] or normalized in context["addresses"]):
            return True
        try:
            return ipaddress.ip_address(normalized).is_loopback
        except ValueError:
            return normalized == "localhost"

    def _resolve(self, host, port, *args, **kwargs):
        if not self.allowed_host(host):
            raise OSError("NetworkManager blocked unmanaged DNS; use the managed resolver")
        context = CONNECTION.get()
        pinned = context.get("pinned") if context and hostname(host) == context["host"] else ()
        if pinned:
            result = []
            for address in pinned:
                try:
                    result.extend(self.originals["getaddrinfo"](address, port, *args, **kwargs))
                except socket.gaierror:
                    continue
        else:
            result = self.originals["getaddrinfo"](host, port, *args, **kwargs)
        if hostname(host) == self.state.get("proxy_host"):
            self.state["proxy_addresses"] = tuple({item[4][0] for item in result})
        if context and hostname(host) == context["host"]:
            context["addresses"].update(item[4][0] for item in result)
        return result

    def install_dns(self):
        if self.dns_installed:
            return
        socket.getaddrinfo = self._resolve

        def byname(host):
            return self._resolve(host, None, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]

        def byname_ex(host):
            return str(host), [], list(dict.fromkeys(item[4][0] for item in self._resolve(host, None, socket.AF_INET)))

        def reverse(host):
            if self.state["active"]:
                raise OSError("NetworkManager requires DNS-over-HTTPS for reverse lookups while proxy is active")
            return self.originals["gethostbyaddr"](host)

        socket.gethostbyname, socket.gethostbyname_ex, socket.gethostbyaddr = byname, byname_ex, reverse
        self.dns_installed = True

    def remove_dns(self):
        for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
            setattr(socket, name, self.originals[name])
        self.dns_installed = False

    def _check_address(self, address):
        if isinstance(address, tuple) and address and not self.allowed_host(address[0]):
            raise OSError("NetworkManager blocked an unmanaged direct connection")

    def install_socket(self):
        if self.socket_installed:
            return

        def connect(sock, address):
            self._check_address(address)
            return self.originals["socket_connect"](sock, address)

        def connect_ex(sock, address):
            self._check_address(address)
            return self.originals["socket_connect_ex"](sock, address)

        def sendto(sock, data, *args):
            if args:
                self._check_address(args[-1])
            return self.originals["socket_sendto"](sock, data, *args)

        socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto = connect, connect_ex, sendto
        self.socket_installed = True

    def remove_socket(self):
        for name in ("connect", "connect_ex", "sendto"):
            setattr(socket.socket, name, self.originals["socket_" + name])
        self.socket_installed = False
