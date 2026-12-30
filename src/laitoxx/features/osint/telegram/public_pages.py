from __future__ import annotations

import html
import re
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests

from laitoxx.core.settings.network_manager import get_session

from .images import shrink

MAX_PAGE = 3_000_000
MAX_PHOTO = 400_000
TIMEOUT = 15
HEADERS = {"User-Agent": "Laitoxx", "Accept-Language": "en"}
_PHOTO_HOSTS = ("telesco.pe", "cdn-telegram.org")
_NAME = r"([A-Za-z][A-Za-z0-9_]{3,31})(?![A-Za-z0-9_])"
_LINKS = re.compile(
    rf"(?<![\w@/.])@{_NAME}|(?:t|telegram)\.me/(?:s/)?{_NAME}|tg://resolve\?domain={_NAME}|(?<![\w.-]){_NAME}\.t\.me(?![\w.])")
_RESERVED = {
    "share", "joinchat", "addstickers", "addemoji", "addtheme", "addlist", "proxy", "socks", "login", "boost", "contact", "invoice",
    "setlanguage", "confirmphone", "giftcode", "stars", "telegram_me", "iv"}
_COUNT = re.compile(r"([\d.,\s\u00a0]+)([KM]?)\s*(subscriber|member)", re.IGNORECASE)
_SCALE = {"": 1, "K": 1_000, "M": 1_000_000}


@dataclass(frozen=True)
class Place:
    kind: str
    title: str
    username: str
    members: int
    photo: str = ""
    links: frozenset[str] = frozenset()


def names_in(texts: Iterable[str]) -> list[str]:
    found = [next(filter(None, match.groups())).casefold() for text in texts for match in _LINKS.finditer(text or "")]
    return [name for name in found if name not in _RESERVED]


def _number(text: str) -> tuple[int, str] | None:
    match = _COUNT.search(text)
    if match is None:
        return None
    digits, scale = re.sub(r"\s", "", match[1]), match[2].upper()
    value = float(digits.replace(",", ".")) if scale else float(re.sub(r"\D", "", digits) or 0)
    return round(value * _SCALE[scale]), match[3].casefold()


def _meta(page: str, name: str) -> str:
    match = re.search(rf'<meta property="og:{name}" content="([^"]*)"', page)
    return html.unescape(match[1]).strip() if match else ""


def parse_page(name: str, page: str) -> Place | None:
    # I take only pages with subscribers or members, so people and bots never become public places.
    counter = re.search(r'tgme_page_extra">([^<]*)<', page) or re.search(
        r'counter_value">([^<]*</span>\s*<span class="counter_type">subscribers?)', page)
    amount = _number(re.sub(r"<[^>]*>", " ", counter[1])) if counter else None
    if amount is None:
        return None
    links = frozenset(names_in(html.unescape(link) for link in re.findall(r'href="([^"]*)"', page))) - {name}
    return Place("channel" if amount[1] == "subscriber" else "group", _meta(page, "title"), name, amount[0], _meta(page, "image"), links)


def _load(url: str, limit: int) -> tuple[str, bytes]:
    with get_session().get(url, headers=HEADERS, timeout=TIMEOUT, stream=True) as response:
        response.raise_for_status()
        data = bytearray()
        for part in response.iter_content(65_536):
            data += part
            if len(data) > limit:
                raise requests.RequestException("The answer is too large")
        return response.url, bytes(data)


def read_place(name: str) -> Place | None:
    address, data = _load(f"https://t.me/s/{name}", MAX_PAGE)
    return parse_page(name, data.decode("utf-8", "replace")) if urlsplit(address).hostname == "t.me" else None


def read_photo(place: Place) -> str:
    parts = urlsplit(place.photo)
    if parts.scheme != "https" or not (parts.hostname or "").endswith(tuple(f".{host}" for host in _PHOTO_HOSTS)):
        return ""
    try:
        return shrink(_load(place.photo, MAX_PHOTO)[1])
    except requests.RequestException:
        return ""
