from __future__ import annotations

import socket

from laitoxx.core.settings.network_dns import query_doh
from laitoxx.core.settings.network_manager import NetworkManager

_QTYPE = {"A": 1, "NS": 2, "CNAME": 5, "SOA": 6, "MX": 15, "TXT": 16, "AAAA": 28, "CAA": 257, "PTR": 12}


def query_dns(name: str, record_type: str, timeout: float = 8) -> list[str]:


    kind = record_type.upper()
    qtype = _QTYPE.get(kind)
    if qtype is None:
        raise ValueError(f"Unsupported DNS record type: {record_type}")
    if not NetworkManager.is_active():
        if kind in {"A", "AAAA"}:
            family = socket.AF_INET if kind == "A" else socket.AF_INET6
            try:
                return sorted({item[4][0] for item in socket.getaddrinfo(name, None, family, socket.SOCK_STREAM)})
            except (OSError, socket.gaierror):
                pass
        try:
            import dns._features

            # I keep UDP and TCP DNS usable when optional QUIC imports fail.
            dns._features.force("doq", False)
            import dns.resolver

            resolver = dns.resolver.Resolver()
            resolver.timeout = min(3, timeout)
            resolver.lifetime = timeout
            answer = resolver.resolve(name, kind, raise_on_no_answer=False)
            return sorted({item.to_text().strip() for item in answer}) if answer.rrset else []
        except (ImportError, AttributeError):
            pass
        except Exception:
            pass
    try:
        payload = query_doh(name, qtype, timeout, force_proxy=NetworkManager.is_active())
    except Exception:
        return []
    if int(payload.get("Status", -1)) != 0:
        return []
    return sorted(
        {
            str(item.get("data", "")).strip()
            for item in payload.get("Answer", [])
            if isinstance(item, dict) and int(item.get("type", -1)) == qtype and item.get("data")
        }
    )
