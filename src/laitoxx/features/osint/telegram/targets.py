from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from .errors import TelegramError

_USERNAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{2,31}")
_INVITE = re.compile(r"[A-Za-z0-9_-]{10,40}")
_HOSTS = {"t.me", "telegram.me", "telegram.dog"}


@dataclass(frozen=True)
class Target:
    kind: str
    value: str


def _username(value: str) -> Target:
    if not _USERNAME.fullmatch(value):
        raise TelegramError("target")
    return Target("username", value)


def _invite(value: str) -> Target:
    if not _INVITE.fullmatch(value):
        raise TelegramError("target")
    return Target("invite", value)


def _link(text: str) -> Target | None:
    parts = urlsplit(text if "://" in text else f"https://{text}")
    host = (parts.hostname or "").removeprefix("www.")
    if parts.scheme == "tg":
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        if host == "resolve" and "phone" in query:
            return parse_target("+" + query["phone"].lstrip("+"))
        if host == "resolve":
            return _username(query.get("domain", ""))
        return _invite(query.get("invite", "")) if host == "join" else None
    if host.endswith(".t.me"):
        return _username(host.removesuffix(".t.me"))
    if parts.scheme not in {"http", "https"} or host not in _HOSTS:
        return None
    path = [item for item in parts.path.split("/") if item]
    if path[:1] == ["s"]:
        path = path[1:]
    if not path or path[0] == "c":
        raise TelegramError("target")
    if path[0] == "joinchat":
        return _invite(path[1] if len(path) > 1 else "")
    if path[0].startswith("+"):
        value = path[0][1:]
        return parse_target(path[0]) if value.isdecimal() else _invite(value)
    return _username(path[0])


def parse_target(text: str) -> Target:
    text = text.strip()
    if text.startswith("+"):
        digits = re.sub(r"[\s().-]", "", text[1:])
        if digits.isascii() and digits.isdecimal() and 7 <= len(digits) <= 15:
            return Target("phone", digits)
        raise TelegramError("target")
    if re.fullmatch(r"-?[0-9]{1,16}", text):
        return Target("id", text)
    if not text.startswith("@") and ("/" in text or ":" in text or "." in text):
        if target := _link(text):
            return target
        raise TelegramError("target")
    return _username(text.removeprefix("@"))
