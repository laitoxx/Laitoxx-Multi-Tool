from __future__ import annotations

import json
from html.parser import HTMLParser
from urllib.parse import urljoin

from laitoxx.shared.identifiers import handle, profile_handle, web_url

from .profile_fields import linked_data_facts, read_public_api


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
        "profile_facts": {},
    }
    target = handle(username)
    canonical = web_url(profile_url)
    if not target or not canonical:
        return result
    account = read_public_api(body, page_url, username)
    if account:
        return {**result, **account}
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
        result["profile_facts"] = linked_data_facts(item, subject)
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
