from __future__ import annotations

import ipaddress
import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

from laitoxx.features.utilities.ioc_extractor import PATTERNS

from .brands import imitated
from .parser import organization

MAX_LINKS = 300
_SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "ow.ly", "cutt.ly", "rebrand.ly", "clck.ru", "vk.cc", "t.ly",
    "shorturl.at", "rb.gy", "tiny.cc", "bit.do", "u.to", "s.id", "goo.su",
}
_VISIBLE = re.compile(r"^(?:https?://)?((?:[\w-]+\.)+[^\W\d_]{2,24})(?:[/:?#]\S*)?$", re.I)


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").casefold().strip(".")
    except ValueError:
        return ""


def unwrap(url: str) -> str:
    # I open the wrappers of Outlook and Google, because they hide the address the sender really used.
    host = _host(url)
    key = "url" if host.endswith(".safelinks.protection.outlook.com") else "q" if host == "www.google.com" else ""
    if not key or (key == "q" and urlsplit(url).path != "/url"):
        return url
    target = parse_qs(urlsplit(url).query).get(key, [""])[0]
    return target if target.startswith(("http://", "https://")) else url


def _flags(url: str, text: str) -> list[str]:
    scheme = url.partition(":")[0].casefold()
    if scheme in {"javascript", "data", "vbscript", "file"}:
        return ["script"]
    host, flags = _host(url), []
    try:
        ipaddress.ip_address(host)
        flags.append("ip_host")
    except ValueError:
        if not host.isascii() or any(label.startswith("xn--") for label in host.split(".")):
            flags.append("punycode")
    if host.removeprefix("www.") in _SHORTENERS:
        flags.append("shortener")
    if "@" in url.partition("://")[2].partition("/")[0]:
        flags.append("userinfo")
    shown = _VISIBLE.match(text.strip())
    if shown and host and organization(shown.group(1)) != organization(host):
        flags.append("mismatch")
    return flags


def extract_links(text: str, html: str) -> dict:
    links: dict[tuple[str, str], dict] = {}
    remote, tracking, forms = set(), 0, []

    def add(url: str, shown: str) -> None:
        target = unwrap(url.strip())
        if target and len(links) < MAX_LINKS:
            host = _host(target)
            brand, way = imitated(host)
            flags = _flags(target, shown) + ([way] if way else [])
            links.setdefault((target, shown), {"url": target, "text": shown, "host": host, "flags": flags, "brand": brand})

    if html:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup.find_all(["a", "area"], href=True):
            # I drop spaces inside schemes, because browsers ignore them and still run the script.
            url = re.sub(r"[\t\r\n]", "", tag["href"]).strip()
            if not url.casefold().startswith(("mailto:", "tel:", "#", "cid:")):
                add(url, " ".join(tag.get_text(" ").split())[:200])
        for tag in soup.find_all("form"):
            forms.append(str(tag.get("action") or "")[:500])
        for tag in soup.find_all("img", src=True):
            url = tag["src"].strip()
            if url.startswith(("http://", "https://", "//")):
                remote.add(_host(url if not url.startswith("//") else f"https:{url}"))
                sizes = [str(tag.get(name) or "").removesuffix("px") for name in ("width", "height")]
                tracking += all(size in {"0", "1"} for size in sizes)
    known = {url for url, _ in links}
    for match in PATTERNS["url"].finditer(text):
        url = unwrap(match.group().rstrip(".,;:!?)]}'\">"))
        if url not in known:
            known.add(url)
            add(url, "")
    return {"items": list(links.values()), "image_hosts": sorted(filter(None, remote)), "tracking": tracking, "forms": forms}
