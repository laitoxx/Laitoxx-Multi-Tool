from __future__ import annotations

import re
from typing import Any

from laitoxx.shared.identifiers import ton_address

from .provider.toncenter import TonCenterError

_DOMAIN = re.compile(r"(?:[a-z0-9-]+\.)+ton|[a-z0-9_-]+\.t\.me")


def is_domain(value: str) -> bool:
    return bool(_DOMAIN.fullmatch(value.strip().casefold()))


def wallet_address(client: Any, value: str) -> str:
    # I accept only the wallet record of a domain: its owner can use another wallet for payments.
    if address := ton_address(value):
        return address
    if not is_domain(value):
        return ""
    domain = value.strip().casefold()
    try:
        answer = client.v3("dns/records", {"domain": domain})
    except TonCenterError:
        return ""
    return next((ton_address(row.get("dns_wallet") or "") for row in answer.get("records") or [] if row.get("domain") == domain), "")
