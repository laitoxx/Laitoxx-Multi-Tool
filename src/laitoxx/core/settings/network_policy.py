from __future__ import annotations

import ipaddress
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlsplit

from .paths import RESOURCES_DIR

_FIELDS = ("proxy_domains", "direct_domains", "proxy_networks", "direct_networks")


def hostname(value):
    if isinstance(value, bytes):
        value = value.decode("ascii")
    text = str(value).strip()
    if "://" in text:
        text = urlsplit(text).hostname or ""
    text = text.rstrip(".").strip("[]").lower()
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return text.encode("idna").decode("ascii")


def normalize_routing(value=None):
    data = dict(value or {})
    output = {"bypass_defaults": bool(data.get("bypass_defaults", True))}
    for scope in ("application", "plugins"):
        source = data if scope == "application" else data.get("plugins", {})
        target = {}
        for field in _FIELDS:
            values = source.get(field, [])
            if isinstance(values, str):
                values = values.replace(",", "\n").splitlines()
            target[field] = list(dict.fromkeys(_rule(item, "networks" in field) for item in values if str(item).strip()))
        if scope == "plugins":
            target["mode"] = source.get("mode", "inherit")
            if target["mode"] not in {"inherit", "proxy", "direct"}:
                raise ValueError("Invalid plugin routing mode")
            output[scope] = target
        else:
            output.update(target)
    return output


def _rule(value, network):
    value = str(value).strip()
    if network:
        return str(ipaddress.ip_network(value, strict=False))
    value = value.removeprefix("*.").lstrip(".")
    if any(char in value for char in "/:@ \\?") or not value:
        raise ValueError("Expected a domain suffix, for example example.org or .ru")
    normalized = hostname(value)
    if any(not part or part.startswith("-") or part.endswith("-") or
           any(not (char.isalnum() or char == "-") for char in part) for part in normalized.split(".")):
        raise ValueError("Invalid domain rule")
    return normalized


def _range_of(line, version):
    address, _, prefix = line.partition("/")
    bits = 32 if version == 4 else 128
    length = int(prefix) if prefix else bits
    if version == 4:
        parts = address.split(".")
        start = (int(parts[0]) << 24) | (int(parts[1]) << 16) | (int(parts[2]) << 8) | int(parts[3])
    else:
        start = int(ipaddress.IPv6Address(address))
    size = 1 << (bits - length)
    start &= ~(size - 1)
    return start, start + size - 1


@lru_cache(maxsize=1)
def country_ranges():
    output = {}
    for version in (4, 6):
        ranges = []
        for country in ("ru", "cn"):
            path = RESOURCES_DIR / "network" / f"{country}-ipv{version}.txt"
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    ranges.append(_range_of(line, version))
        ranges.sort()
        starts, ends = [], []
        for start, end in ranges:
            if ends and start <= ends[-1] + 1:
                if end > ends[-1]:
                    ends[-1] = end
            else:
                starts.append(start)
                ends.append(end)
        output[version] = (starts, ends)
    return output


def default_country(address):
    starts, ends = country_ranges()[address.version]
    index = bisect_right(starts, int(address)) - 1
    return index >= 0 and int(address) <= ends[index]


@dataclass(frozen=True)
class Route:
    proxy: bool
    reason: str
    addresses: tuple[str, ...] = ()


class RoutingPolicy:
    def __init__(self, data=None):
        self.data = normalize_routing(data)
        self.networks = {}
        for scope, rules in (("application", self.data), ("plugins", self.data["plugins"])):
            for action in ("proxy", "direct"):
                self.networks[scope, action] = tuple(ipaddress.ip_network(value) for value in rules[action + "_networks"])

    def _scopes(self, scope):
        return ("plugins", "application") if scope == "plugin" else ("application",)

    def explicit(self, host, scope="application", addresses=()):
        for group in self._scopes(scope):
            rules = self.data if group == "application" else self.data["plugins"]
            for action in ("proxy", "direct"):
                domain = any(host == rule or host.endswith("." + rule) for rule in rules[action + "_domains"])
                matches = [any(ipaddress.ip_address(ip) in net for net in self.networks[group, action]) for ip in addresses]
                network = bool(matches) and (any(matches) if action == "proxy" else all(matches))
                if domain or network:
                    return Route(action == "proxy", group + ":" + action, tuple(addresses))
            if group == "plugins" and rules["mode"] != "inherit":
                return Route(rules["mode"] == "proxy", "plugins:" + rules["mode"], tuple(addresses))
        return None

    def decide(self, host, scope="application", addresses=()):
        explicit = self.explicit(host, scope, addresses)
        if explicit:
            return explicit
        try:
            if ipaddress.ip_address(host).is_loopback:
                return Route(False, "loopback", tuple(addresses))
        except ValueError:
            if host == "localhost":
                return Route(False, "loopback")
        if self.data["bypass_defaults"]:
            if any(host == suffix or host.endswith("." + suffix) for suffix in ("ru", "su", "cn")):
                return Route(False, "default domain bypass", tuple(addresses))
            if addresses and all(default_country(ipaddress.ip_address(ip)) for ip in addresses):
                return Route(False, "default RU/CN allocation bypass", tuple(addresses))
        return Route(True, "default proxy", tuple(addresses))

    def needs_addresses(self, host, scope):
        for group in self._scopes(scope):
            rules = self.data if group == "application" else self.data["plugins"]
            for action in ("proxy", "direct"):
                if any(host == rule or host.endswith("." + rule) for rule in rules[action + "_domains"]):
                    return False
                if self.networks[group, action]:
                    return True
            if group == "plugins" and rules["mode"] != "inherit":
                return False
        return self.data["bypass_defaults"] and self.decide(host, scope).proxy
