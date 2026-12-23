from __future__ import annotations

import ipaddress
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

_ADDRESS = re.compile(r"\[(?:IPv6:)?([0-9a-f:.]{3,45})\]|\(([0-9a-f:.]{3,45})\)|(?<![\w.])((?:\d{1,3}\.){3}\d{1,3})(?![\w.])", re.I)
_ENCRYPTED = re.compile(r"\b(?:e?smtps|esmtpsa|utf8smtpsa?|lmtps|https)\b|\bTLS|cipher=", re.I)


def parse_date(value: str) -> datetime | None:
    try:
        moment = parsedate_to_datetime(value.strip())
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    try:
        return (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).astimezone(UTC)
    except (OverflowError, ValueError):
        return None


def _ip(text: str) -> str:
    for match in _ADDRESS.finditer(text):
        try:
            return str(ipaddress.ip_address(next(filter(None, match.groups()))))
        except ValueError:
            continue
    return ""


def is_public(value: str) -> bool:
    try:
        return ipaddress.ip_address(value).is_global
    except ValueError:
        return False


def parse_received(value: str) -> dict:
    text = " ".join(value.split())
    details, _, stamp = text.rpartition(";")
    details = details or text
    # I look for the receiving server outside brackets, because a sender may write any words in its greeting.
    plain = re.sub(r"\([^()]*\)", lambda match: " " * len(match.group()), details)
    by = re.search(r"\bby\s+(\S+)", plain, re.I)
    origin = details[: by.start()] if by else details
    sender = re.match(r"\s*from\s+(\S+)", origin, re.I)
    protocol = re.search(r"\bwith\s+(\S+)", plain[by.end():] if by else plain, re.I)
    moment = parse_date(stamp)
    # I prefer the address in brackets: the server saw it, while the name before them is the sender's own claim.
    seen = origin.partition("(")[2]
    address = (_ip(f"({seen}") or _ip(origin)) if sender else ""
    return {
        "from": sender.group(1).strip("[]();") if sender else "",
        "ip": address,
        "public": is_public(address),
        "by": by.group(1).strip("();") if by else "",
        "protocol": protocol.group(1).strip("();") if protocol else "",
        "encrypted": bool(_ENCRYPTED.search(details)),
        "time": moment.isoformat() if moment else "",
        "delay": None,
    }


def build_route(received: list[str]) -> list[dict]:
    # I reverse the headers because every server adds its own line on top.
    hops = [parse_received(value) for value in reversed(received[:60])]
    previous = None
    for hop in hops:
        if hop["time"]:
            moment = datetime.fromisoformat(hop["time"])
            if previous:
                hop["delay"] = int((moment - previous).total_seconds())
            previous = moment
    return hops


def origin_ip(hops: list[dict], originating: str = "") -> str:
    declared = _ip(f"[{originating.strip(' []')}]")
    if is_public(declared):
        return declared
    return next((hop["ip"] for hop in hops if hop["public"]), "")
