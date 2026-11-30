import ipaddress
import threading
import time
from collections import OrderedDict

from .network_context import FORCE_PROXY

_CACHE = OrderedDict()
_LOCK = threading.Lock()


def clear_dns_cache():
    with _LOCK:
        _CACHE.clear()


def query_doh(name, kind, timeout=8, *, force_proxy=False):
    from .network_manager import new_session

    token = FORCE_PROXY.set(force_proxy)
    try:
        with new_session() as session:
            response = session.get("https://dns.google/resolve", params={"name": name, "type": kind},
                                   headers={"Accept": "application/dns-json"}, timeout=timeout, allow_redirects=False)
            response.raise_for_status()
            data = response.json()
            return data if isinstance(data, dict) else {}
    finally:
        FORCE_PROXY.reset(token)


def protected_addresses(host):
    with _LOCK:
        row = _CACHE.get(host)
        if row and row[0] > time.monotonic():
            _CACHE.move_to_end(host)
            return row[1]
    values, ttl = [], 300
    try:
        for kind in (1, 28):
            data = query_doh(host, kind, timeout=5, force_proxy=True)
            if data.get("Status") != 0:
                continue
            for item in data.get("Answer", []):
                if item.get("type") == kind:
                    values.append(str(ipaddress.ip_address(item["data"])))
                    ttl = min(ttl, max(0, int(item.get("TTL", 60))))
    except (OSError, ValueError, TypeError, KeyError):
        values = []
    # I retain failed resolutions briefly and keep the destination on the proxy route.
    result = tuple(dict.fromkeys(values))
    with _LOCK:
        _CACHE[host] = time.monotonic() + (ttl if result else 15), result
        _CACHE.move_to_end(host)
        while len(_CACHE) > 512:
            _CACHE.popitem(last=False)
    return result
