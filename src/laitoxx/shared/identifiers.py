from __future__ import annotations

import base64
import binascii
import ipaddress
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def handle(value: str) -> str:
    value = unicodedata.normalize("NFC", str(value)).strip().removeprefix("@")
    return value.casefold() if value and not re.search(r"[\s/:@]", value) else ""


def hostname(value: str) -> str:
    if not isinstance(value, str):
        return ""
    try:
        parsed = urlsplit(value if "://" in value else "//" + value)
        name = (parsed.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        if parsed.username or not name or any(not part for part in name.split(".")):
            return ""
        if not re.fullmatch(r"[a-z0-9.-]+", name):
            return ""
        return name
    except (ValueError, UnicodeError):
        return ""


def web_url(value: str) -> str:

    try:
        parsed = urlsplit(str(value).strip())
        host = hostname(value)
        if parsed.scheme not in {"http", "https"} or not host or parsed.username:
            return ""
        port = parsed.port
        netloc = host + (f":{port}" if port and port != (443 if parsed.scheme == "https" else 80) else "")
        query = urlencode(
            sorted(
                (k, v)
                for k, v in parse_qsl(parsed.query, keep_blank_values=True)
                if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}
            )
        )
        return urlunsplit(("https", netloc, parsed.path.rstrip("/") or "/", query, ""))
    except (ValueError, UnicodeError):
        return ""


def email(value: str) -> str:
    parts = str(value).strip().rsplit("@", 1)
    if len(parts) != 2 or not parts[0] or re.search(r"\s", parts[0]):
        return ""
    domain = hostname(parts[1]) if not re.search(r"[/?:#]", parts[1]) else ""
    return parts[0] + "@" + domain if domain else ""


def phone(value: str) -> str:
    value = re.sub(r"[\s().-]", "", str(value))
    return value if re.fullmatch(r"\+[1-9]\d{6,14}", value) else ""


def ip_address(value: str) -> str:
    try:
        return str(ipaddress.ip_address(str(value).strip()))
    except ValueError:
        return ""


def ton_address(value: str) -> str:

    value = str(value).strip()
    if re.fullmatch(r"(?:0|-1):[\da-fA-F]{64}", value):
        return value.lower()
    if not re.fullmatch(r"[A-Za-z0-9_+/\-]{48}", value):
        return ""
    try:
        raw = base64.b64decode(value, altchars=b"-_", validate=True)
        if len(raw) != 36 or raw[0] not in {0x11, 0x51} or raw[1] not in {0, 255}:
            return ""
        if binascii.crc_hqx(raw[:34], 0).to_bytes(2, "big") != raw[34:]:
            return ""
        workchain = int.from_bytes(raw[1:2], "big", signed=True)
        return f"{workchain}:{raw[2:34].hex()}"
    except (ValueError, binascii.Error):
        return ""


def profile_handle(url: str) -> str:

    canonical = web_url(url)
    if not canonical:
        return ""
    parsed = urlsplit(canonical)
    parts = parsed.path.strip("/").split("/")
    host = parsed.hostname.removeprefix("www.")
    if host in {"github.com", "gitlab.com", "x.com", "twitter.com", "instagram.com", "t.me"}:
        return handle(parts[0]) if len(parts) == 1 else ""
    if host == "reddit.com" and len(parts) == 2 and parts[0] in {"user", "u"}:
        return handle(parts[1])
    return ""


def ton_friendly(value: str, *, bounceable=True) -> str:
    canonical = ton_address(value)
    if not canonical:
        return ""
    workchain, digest = canonical.split(":")
    raw = bytes([0x11 if bounceable else 0x51, int(workchain) & 255]) + bytes.fromhex(digest)
    return base64.urlsafe_b64encode(raw + binascii.crc_hqx(raw, 0).to_bytes(2, "big")).decode()
