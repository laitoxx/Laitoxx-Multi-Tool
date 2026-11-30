from __future__ import annotations

import json
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from laitoxx.shared.identifiers import handle, profile_handle, web_url


class ProfileParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.documents, self.links = [], []
        self._script, self._parts = False, []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self._script, self._parts = True, []
        if tag == "a" and "me" in (attrs.get("rel") or "").split():
            self.links.append(attrs.get("href") or "")

    def handle_data(self, data):
        if self._script:
            self._parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._script:
            try:
                self.documents.append(json.loads("".join(self._parts)))
            except ValueError:
                pass
            self._script = False


def extract_profile_evidence(body: str, page_url: str, profile_url: str, username: str, site: str) -> dict:

    result = {
        "observed_username": "",
        "account_id": "",
        "display_name": "",
        "bio": "",
        "profile_links": [],
        "profile_evidence": [],
        "identity_avatar_url": "",
    }
    target = handle(username)
    canonical = web_url(profile_url)
    if not target or not canonical:
        return result
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        data = None
    row, username_key = None, ""
    host = (urlsplit(page_url).hostname or "").lower()
    if site.casefold() == "github" and host == "api.github.com" and isinstance(data, dict):
        row, username_key = data, "login"
    elif site.casefold() == "gitlab" and host == "gitlab.com" and isinstance(data, list):
        candidates = [r for r in data if isinstance(r, dict) and handle(r.get("username", "")) == target]
        row, username_key = (candidates[0] if len(candidates) == 1 else None), "username"
    elif site.casefold() == "reddit" and host in {"www.reddit.com", "reddit.com"} and isinstance(data, dict):
        row, username_key = data.get("data"), "name"
    if isinstance(row, dict) and handle(row.get(username_key, "")) == target:
        result.update(
            observed_username=str(row[username_key]),
            account_id=str(row.get("id") or ""),
            display_name=str(row.get("name") or ""),
            bio=str(row.get("bio") or "")[:2000],
            identity_avatar_url=str(row.get("avatar_url") or row.get("icon_img") or ""),
        )
        result["profile_links"] = [url for key in ("blog", "website_url") if (url := web_url(row.get(key) or ""))]
        result["profile_evidence"] = [f"Exact public API username at {page_url}"]
        return result
    if len(body) > 2_000_000:
        return result
    parser = ProfileParser()
    parser.feed(body)
    documents = []
    for item in parser.documents:
        if isinstance(item, dict):
            documents.extend(item.get("@graph", []) if isinstance(item.get("@graph"), list) else [item])
        elif isinstance(item, list):
            documents.extend(item)
    for item in documents[:100]:
        if not isinstance(item, dict) or item.get("@type") not in ("Person", "ProfilePage"):
            continue
        subject = item.get("mainEntity", item)
        if not isinstance(subject, dict) or subject.get("@type") != "Person":
            continue
        if web_url(subject.get("url") or "") != canonical:
            continue
        result.update(
            observed_username=username,
            display_name=str(subject.get("name") or "")[:200],
            bio=str(subject.get("description") or "")[:2000],
        )
        links = subject.get("sameAs") or []
        links = [links] if isinstance(links, str) else links
        links = links if isinstance(links, list) else []
        result["profile_links"].extend(web_url(v) for v in links[:30] if isinstance(v, str) and web_url(v))
        result["profile_evidence"].append(f"Person JSON-LD matched exact profile URL at {page_url}")
    if web_url(page_url) == canonical and profile_handle(profile_url) == target:
        result["observed_username"] = username
        result["profile_links"].extend(
            web_url(urljoin(page_url, v)) for v in parser.links[:30] if web_url(urljoin(page_url, v))
        )
        if parser.links:
            result["profile_evidence"].append(f"Explicit rel=me links on exact profile page {page_url}")
    result["profile_links"] = sorted(set(result["profile_links"]))
    return result
