from __future__ import annotations

import ipaddress

from .. import provider_common as _common
from ..models import ProviderResult

_cached_json = _common._cached_json
_run = _common._run
_status_data = _common._status_data

NAME = "NetAPI"
NOT_SEEN = "not seen by NetAPI sensors"


def _finding(answer) -> dict:
    # I keep "not listed" neutral: it only means that the sensors have not seen the address, not that it is safe.
    if not isinstance(answer, dict) or "listed_now" not in answer:
        raise ValueError("unexpected answer from NetAPI")
    if not answer.get("listed_ever"):
        return {"listing": NOT_SEEN}
    return {
        "listing": "listed now" if answer["listed_now"] else "listed in the past, not in the current list",
        "reason": answer.get("block_reason") or "",
        "first_seen": answer.get("first_seen") or "",
        "last_seen": answer.get("last_seen") or "",
    }


def netapi(ip: str) -> ProviderResult:
    address = ipaddress.ip_address(ip)
    if address.version != 4 or not address.is_global:
        return ProviderResult(NAME, "no_data", error="NetAPI accepts only public IPv4 addresses")

    def load() -> ProviderResult:
        status, answer = _status_data(
            _cached_json(
                "netapi",
                ip,
                "https://netapi.com/api-json/",
                params={"method": "compromised-check", "value": ip},
                ttl=3600,
            )
        )
        return ProviderResult(NAME, status, _finding(answer))

    return _run(NAME, load)
