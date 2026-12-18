from __future__ import annotations

import ipaddress
import socket
import urllib.parse
from typing import NamedTuple

from .limits import PluginPermissions

_LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".intranet", ".lan", ".home.arpa", ".corp")
_METADATA_HOSTS = {"metadata", "metadata.google.internal", "instance-data", "instance-data.ec2.internal"}


class PluginNetworkDenied(PermissionError):
    pass


class Destination(NamedTuple):
    host: str
    addresses: tuple[str, ...] | None


def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _proxy_active() -> bool:
    from laitoxx.core.settings.network_manager import NetworkManager

    return NetworkManager.is_active()


def _addresses(host: str) -> tuple[str, ...]:
    if _proxy_active():
        # I resolve through protected DNS because the local resolver is blocked while a proxy route is active.
        from laitoxx.core.settings.network_dns import protected_addresses

        return tuple(protected_addresses(host))
    try:
        rows = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except OSError:
        return ()
    return tuple(dict.fromkeys(row[4][0].split("%", 1)[0] for row in rows))


def resolve_destination(url: str, permissions: PluginPermissions) -> Destination:
    parsed = urllib.parse.urlsplit(str(url))
    if parsed.scheme not in ("http", "https"):
        raise PluginNetworkDenied("Plugins may only request http and https URLs")
    if parsed.username or parsed.password:
        raise PluginNetworkDenied("Plugin URLs may not embed credentials")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise PluginNetworkDenied("Plugin URL has no host")
    try:
        _port = parsed.port
    except ValueError as error:
        raise PluginNetworkDenied("Plugin URL has an invalid port") from error
    if not permissions.allows_host(host):
        raise PluginNetworkDenied(f"Plugin manifest does not permit requests to {host}")
    if permissions.local_network:
        return Destination(host, None)
    if host == "localhost" or host.endswith(_LOCAL_SUFFIXES) or host in _METADATA_HOSTS or "." not in host.strip("[]"):
        try:
            ipaddress.ip_address(host.strip("[]"))
        except ValueError as error:
            raise PluginNetworkDenied(f"Plugin requests to local host names are blocked: {host}") from error
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None
    if literal is not None:
        if not _public(str(literal)):
            raise PluginNetworkDenied(f"Plugin requests to non-public address {literal} are blocked")
        return Destination(host, (str(literal),))
    addresses = _addresses(host)
    blocked = [item for item in addresses if not _public(item)]
    if blocked:
        raise PluginNetworkDenied(f"{host} resolves to non-public address {blocked[0]}")
    if _proxy_active():
        # I leave connection routing to the proxy layer, which resolves through protected DNS on its own.
        return Destination(host, None)
    if not addresses:
        raise PluginNetworkDenied(f"{host} did not resolve to any address")
    return Destination(host, addresses)


def check_destination(url: str, permissions: PluginPermissions) -> str:
    return resolve_destination(url, permissions).host
