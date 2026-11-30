from __future__ import annotations

import json
import re
from collections import deque
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .models import LookupResult


def clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:1200]


def soup_for(text):
    return BeautifulSoup(text, "html.parser")


def visible_soup(text):
    from .response_document import ResponseDocument
    return ResponseDocument(text).visible


def safe_url(value, base=""):
    url = urljoin(base, str(value or ""))
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
        return ""
    return url[:2048]


def query_present(text, query):
    if "@" in query:
        return bool(re.search(r"(?<![\w.+-])" + re.escape(query) + r"(?![\w.-])", text, re.I))

    digits = re.sub(r"\D", "", query)
    variants = {digits, digits[-10:]} if len(digits) == 11 and digits.startswith("7") else {digits}
    return any(re.search(r"(?<!\d)" + r"[\s()+.\-]*".join(v) + r"(?!\d)", text) for v in variants)


def found(result, information, profiles=()):
    cleaned = (clean(value) for value in information)
    result.information = list(dict.fromkeys(value for value in cleaned if value))[:25]
    result.profiles = list(profiles)[:8]
    if result.information or result.profiles:
        result.status, result.reason = "found", "parsed"
        result.evidence = [{"url": result.final_url or result.url, "text": t} for t in result.information]
    return result


def no_data(result):
    result.status, result.reason = "no_data", "explicit_empty"
    return result


def page_guard(source, query, url, page, document=None):
    result = LookupResult(source.id, source.name, query, url, http_status=page.status, final_url=page.url)
    if page.status in {401, 403, 407, 429, 451} or page.status >= 500:
        result.reason = f"http_{page.status}"
        return result, True
    from .response_document import ResponseDocument

    document = document or ResponseDocument(page.text)
    soup = document.visible
    title = clean(soup.title.get_text() if soup.title else "").casefold()
    intro = clean(document.visible_text)[:1200].casefold()
    markers = ("verify you are human", "verifying your browser", "checking your browser", "just a moment",
               "one moment, please", "request has been denied", "access denied", "ddos-guard",
               "проверка браузера", "подтвердите, что вы не робот", "request is being verified", "защита от ddos", "проверка безопасности...")
    if any(m in title + " " + intro for m in markers):
        result.reason = "challenge"
        return result, True
    if page.status not in {200, 404, 410}:
        result.reason = f"http_{page.status}"
        return result, True
    if re.search(r"/(?:login|signin|auth)(?:[/?]|$)", page.url, re.I):
        result.reason = "authentication_required"
        return result, True
    return result, False


def json_value(text):
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


def structured_contacts(soup, query, base):

    info, profiles = [], []
    scripts = soup if isinstance(soup, list) else [s.get_text() for s in soup.select('script[type="application/ld+json"]')[:15]]
    for script in scripts:
        data = json_value(script)
        stack = deque(data if isinstance(data, list) else [data])
        for _ in range(50):
            if not stack:
                break
            obj = stack.popleft()
            if not isinstance(obj, dict):
                continue
            children = obj.get("@graph", [])
            if isinstance(children, list):
                stack.extend(children[:50])
            if not query_present(str(obj.get("email", "")) + " " + str(obj.get("telephone", "")), query):
                continue
            types = obj.get("@type", [])
            types = [types] if isinstance(types, str) else types
            types = {t for t in types if isinstance(t, str)} if isinstance(types, list) else set()
            if not types.intersection({"Person", "Organization", "LocalBusiness"}):
                continue
            name = clean(obj.get("name"))
            if not name:
                continue
            info.append(name)
            for key in ("description", "address", "url"):
                if obj.get(key):
                    info.append(f"{key}: {clean(obj[key])}")
            if "Person" in types:
                picture = obj.get("image")
                if isinstance(picture, dict):
                    picture = picture.get("url")
                profiles.append({"name": name, "url": safe_url(obj.get("url"), base),
                                 "avatar_url": safe_url(picture, base) if picture else "",
                                 "association": "contact_in_public_record"})
    return info, profiles
