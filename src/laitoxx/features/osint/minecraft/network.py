from __future__ import annotations

import base64
import codecs
import ipaddress
from urllib.parse import quote, quote_plus

from .models import MinecraftReport
from .transport import Transport


def murmur3_32(data: bytes, seed: int = 0) -> int:
    c1, c2, mask = 0xCC9E2D51, 0x1B873593, 0xFFFFFFFF
    value = seed & mask
    length = len(data)
    rounded = length & ~3
    for index in range(0, rounded, 4):
        block = int.from_bytes(data[index:index + 4], "little")
        block = (block * c1) & mask
        block = ((block << 15) | (block >> 17)) & mask
        value ^= (block * c2) & mask
        value = ((value << 13) | (value >> 19)) & mask
        value = (value * 5 + 0xE6546B64) & mask
    tail = 0
    remainder = length & 3
    if remainder:
        tail = int.from_bytes(data[rounded:rounded + remainder], "little")
        tail = (tail * c1) & mask
        tail = ((tail << 15) | (tail >> 17)) & mask
        value ^= (tail * c2) & mask
    value ^= length
    value ^= value >> 16
    value = (value * 0x85EBCA6B) & mask
    value ^= value >> 13
    value = (value * 0xC2B2AE35) & mask
    value ^= value >> 16
    return value - (1 << 32) if value & 0x80000000 else value


def favicon_hash(raw: bytes) -> int:
    # I hash the MIME-style base64 text with line breaks, which is how Shodan computes http.favicon.hash.
    return murmur3_32(codecs.encode(raw, "base64"))


def _public_ip(value: str) -> str:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return ""
    return str(address) if address.is_global else ""


def probe_server(transport: Transport, address: str) -> dict:
    fetch = transport.get(f"https://api.mcsrvstat.us/3/{quote(address)}", timeout=10)
    data = fetch.json() if fetch.ok else None
    if not isinstance(data, dict):
        return {"address": address, "state": fetch.state()}
    info = {"address": address, "ip": data.get("ip", ""), "port": data.get("port"), "hostname": data.get("hostname", ""),
            "online": data.get("online", False), "software": data.get("software", ""), "version": data.get("version", ""),
            "protocol": (data.get("protocol") or {}).get("name", "") if isinstance(data.get("protocol"), dict) else ""}
    icon = str(data.get("icon") or "")
    if icon.startswith("data:image/png;base64,"):
        try:
            raw = base64.b64decode(icon.split(",", 1)[1])
            value = favicon_hash(raw)
            info.update(icon=icon, favicon_hash=value,
                        shodan=f"https://www.shodan.io/search?query={quote_plus(f'http.favicon.hash:{value}')}",
                        censys=f"https://search.censys.io/search?q={quote_plus(f'services.http.response.favicons.shodan_hash:{value}')}")
        except ValueError:
            pass
    ip = _public_ip(str(info.get("ip") or ""))
    if ip:
        exposure = transport.get(f"https://internetdb.shodan.io/{ip}", timeout=8)
        details = exposure.json() if exposure.ok else None
        if isinstance(details, dict):
            info["exposure"] = {key: details.get(key) for key in ("ports", "hostnames", "tags", "vulns", "cpes") if details.get(key)}
    return info


def scan_network(transport: Transport, report: MinecraftReport, limit: int = 3) -> None:
    addresses = list(dict.fromkeys(record.address for record in report.servers if record.address))[:limit]
    servers = []
    for address in addresses:
        info = probe_server(transport, address)
        servers.append(info)
        report.status(f"Infrastructure ({address})", info.get("state", "ok"), f"favicon {info['favicon_hash']}" if "favicon_hash" in info else "")
    report.network = {"servers": servers}
