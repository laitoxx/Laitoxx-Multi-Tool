from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Any

from bs4 import BeautifulSoup

from laitoxx.core.settings.paths import RESOURCES_DIR

from .models import Identity, MinecraftReport, ProfileHit, Sanction
from .transport import Fetch, Transport

_TOKEN = re.compile(r"\.([A-Za-z_][\w-]*)|\[(\d+|\*)\]")


@lru_cache(maxsize=1)
def catalog() -> dict:
    return json.loads((RESOURCES_DIR / "minecraft" / "profile_sites.json").read_text(encoding="utf-8"))


def json_path(data: Any, path: str) -> list[Any]:
    if not path.startswith("$"):
        return []
    values = [data]
    for name, index in _TOKEN.findall(path[1:]):
        following = []
        for value in values:
            if name and isinstance(value, dict) and name in value:
                following.append(value[name])
            elif index == "*" and isinstance(value, list):
                following.extend(value)
            elif index and index != "*" and isinstance(value, list) and int(index) < len(value):
                following.append(value[int(index)])
        values = following
    return values


def _document(fetch: Fetch, kind: str) -> Any:
    if kind == "json":
        return fetch.json()
    if kind == "next":
        script = BeautifulSoup(fetch.text, "html.parser").select_one("script#__NEXT_DATA__")
        try:
            return json.loads(script.string or "{}").get("props", {}).get("pageProps", {}) if script else {}
        except ValueError:
            return {}
    return BeautifulSoup(fetch.text, "html.parser")


def _exists(fetch: Fetch, document: Any, rule: dict) -> bool:
    kind, value = rule.get("type"), rule.get("value")
    if kind == "status":
        return fetch.status == int(value)
    if kind == "url":
        return fetch.ok and str(value) in fetch.final_url
    if kind == "absent":
        return fetch.ok and not re.search(str(value), fetch.text, re.IGNORECASE)
    if kind == "nonempty":
        found = json_path(document, str(value)) if not isinstance(document, BeautifulSoup) else []
        return fetch.ok and any(item not in (None, "", [], {}) for item in found)
    return False


def _text(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)[:400]
    return " ".join(str(value).split())[:400]


def _fields(document: Any, rules: list[dict]) -> dict[str, Any]:
    collected: dict[str, Any] = {}
    for rule in rules:
        if isinstance(document, BeautifulSoup):
            values = [" ".join(node.get_text(" ").split()) for node in document.select(rule["path"])]
        else:
            values = json_path(document, rule["path"])
            if rule.get("many") and len(values) == 1 and isinstance(values[0], list):
                values = values[0]
        values = [_text(value) for value in values if value not in (None, "", [], {})]
        if rule.get("match"):
            values = [match.group(1) for value in values if (match := re.search(rule["match"], value))]
        if values:
            collected[rule["name"]] = values[:50] if rule.get("many") else values[0]
    return collected


def check_site(transport: Transport, site: dict, inputs: dict[str, str]) -> tuple[str, ProfileHit | None]:
    request = site["request"]
    profile_url = ""
    for _depth in range(2):
        url = request["url"].format(**inputs)
        fetch = transport.get(url, timeout=8)
        if fetch.error:
            return "error", ProfileHit(site["name"], url, "error", {"error": fetch.error})
        if fetch.blocked:
            return fetch.state(), None
        document = _document(fetch, request.get("type", "html"))
        if not _exists(fetch, document, request.get("exists", {})):
            return "not_found", None
        if request.get("profile", True):
            profile_url = fetch.final_url or url
        following = request.get("next")
        if not following:
            return "found", ProfileHit(site["name"], profile_url, site.get("category", "server"), _fields(document, request.get("fields", [])))
        passed = json_path(document, following["pass"]) if not isinstance(document, BeautifulSoup) else []
        if not passed:
            return "not_found", None
        inputs = {**inputs, "value": str(passed[0])}
        request = following["request"]
    return "not_found", None


def scan_profiles(transport: Transport, report: MinecraftReport, identity: Identity) -> None:
    inputs = {"username": identity.username, "uuid": identity.raw_uuid or identity.offline_uuid.replace("-", ""),
              "dash_uuid": identity.uuid or identity.offline_uuid}
    sites = [site for site in catalog()["sites"] if identity.uuid or "{uuid}" not in site["request"]["url"]]

    def run(site):
        try:
            return site, *check_site(transport, site, inputs)
        except Exception as error:
            return site, "error", ProfileHit(site["name"], "", "error", {"error": f"{type(error).__name__}: {error}"})

    with ThreadPoolExecutor(max_workers=6) as pool:
        for site, state, hit in pool.map(run, sites):
            report.status(site["name"], state, hit.fields.get("error", "") if hit is not None and hit.category == "error" else "")
            if hit is None or hit.category == "error":
                continue
            if hit.category == "sanctions":
                rows = hit.fields.get("Sanctions") or []
                report.sanctions.extend(Sanction(site["name"], "record", reason=row, url=hit.url) for row in rows)
            report.profiles.append(hit)
