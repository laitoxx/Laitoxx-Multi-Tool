from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from laitoxx.core.settings.paths import CACHE_DIR

from .findings import SECURITY_HEADERS

_MAX_RUNS = 20


def _path(url: str, directory: Path | None) -> Path:
    # I leave the scheme out so the same site typed with http and https shares one history.
    key = url.partition("://")[2].rstrip("/")
    return Path(directory or CACHE_DIR / "site_passports") / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.json"


def snapshot(passport: dict) -> dict:
    response, tls = passport["response"], passport["tls"]
    headers = response.get("headers", {})
    facts = {"status": str(response.get("status", "")), "address": response.get("final_url", "")}
    for name in SECURITY_HEADERS:
        # I mask nonces because they differ on every request and would look like a change.
        facts[name] = re.sub(r"'nonce-[^']*'", "'nonce'", headers.get(name, ""))[:500]
    if tls:
        issuer = tls.get("issuer") or {}
        facts["certificate"] = f"{issuer.get('organizationName') or issuer.get('commonName', '')}, {tls.get('not_after', '')}"
    return {
        "collected_at": passport["collected_at"],
        "score": passport["score"],
        "grade": passport["grade"],
        "checked": passport["checked"],
        "findings": passport["findings"],
        "technologies": {item["name"]: item["version"] for item in passport["technologies"]},
        "facts": facts,
    }


def load_runs(url: str, directory: Path | None = None) -> list[dict]:
    try:
        runs = json.loads(_path(url, directory).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    required = {"collected_at", "score", "grade", "checked", "findings", "technologies", "facts"}
    return [run for run in runs if isinstance(run, dict) and required <= set(run)] if isinstance(runs, list) else []


def save_run(url: str, run: dict, directory: Path | None = None) -> None:
    path = _path(url, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps([*load_runs(url, directory), run][-_MAX_RUNS:], ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def _identity(item: dict) -> tuple[str, str]:
    return item["code"], item.get("subject", "")


def compare(previous: dict, current: dict) -> dict:
    # I compare only areas checked in both runs, otherwise a failed probe would look like a fixed problem.
    shared = set(previous["checked"]) & set(current["checked"])
    before = {_identity(item): item for item in previous["findings"] if item["area"] in shared}
    after = {_identity(item): item for item in current["findings"] if item["area"] in shared}
    changes = []
    if "response" in shared:
        old, new = previous["technologies"], current["technologies"]
        known = {name.casefold() for name in old} & {name.casefold() for name in new}
        for name in sorted(old.keys() | new.keys()):
            # I ignore a version that is known in one run only because the version probe is optional.
            if name in old and name in new and (old[name] == new[name] or not old[name] or not new[name]):
                continue
            # I skip names that differ only in letter case because earlier runs could list one product twice.
            if (name not in old or name not in new) and name.casefold() in known:
                continue
            changes.append({"what": name, "before": _version(old, name), "after": _version(new, name)})
    for name in sorted(previous["facts"].keys() | current["facts"].keys()):
        if ("tls" if name == "certificate" else "response") not in shared:
            continue
        values = previous["facts"].get(name, ""), current["facts"].get(name, "")
        if values[0] != values[1]:
            changes.append({"what": name, "before": values[0], "after": values[1]})
    return {
        "previous_at": previous["collected_at"],
        "previous_score": previous["score"],
        "score_change": current["score"] - previous["score"],
        "same_checks": set(previous["checked"]) == set(current["checked"]),
        "added": [item for key, item in after.items() if key not in before],
        "resolved": [item for key, item in before.items() if key not in after],
        "changes": changes,
    }


def _version(technologies: dict, name: str) -> str:
    return "" if name not in technologies else technologies[name] or "+"
