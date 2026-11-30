from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import json
import shutil
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_tree(source: Path, target: Path) -> None:
    shutil.copytree(source, target, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "site-packages"))


def dependencies(requirements: Path) -> dict:
    pending = [Requirement(line.split("#", 1)[0].strip()) for line in requirements.read_text().splitlines()
               if line.split("#", 1)[0].strip()]
    found, seen = {}, set()
    while pending:
        request = pending.pop()
        if request.marker and not request.marker.evaluate():
            continue
        key = canonicalize_name(request.name)
        dist = metadata.distribution(key)
        if request.specifier and dist.version not in request.specifier:
            raise RuntimeError(f"Installed {key}=={dist.version} does not satisfy {request}")
        found[key] = dist
        for extra in {"", *request.extras}:
            if (key, extra) in seen:
                continue
            seen.add((key, extra))
            for raw in dist.requires or []:
                dependency = Requirement(raw)
                if not dependency.marker or dependency.marker.evaluate({"extra": extra}):
                    dependency.marker = None
                    pending.append(dependency)
    return found


def copy_distributions(distributions: dict, target: Path) -> list[dict]:
    inventory = []
    for name, dist in sorted(distributions.items()):
        if name == "binwalk":
            continue
        source_root = Path(dist.locate_file("")).resolve()
        count = 0
        for record in dist.files or []:
            source = Path(dist.locate_file(record)).resolve()
            if not source.is_relative_to(source_root) or not source.is_file():
                continue
            relative = source.relative_to(source_root)
            if "__pycache__" in relative.parts or source.suffix == ".pyc":
                continue
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            count += 1
        if not count:
            raise RuntimeError(f"No relocatable files recorded for {name}")
        inventory.append({"name": name, "version": dist.version, "files": count})
    return inventory


def obtain_assets(lock: Path, cache: Path) -> dict[str, Path]:
    import truststore

    truststore.inject_into_ssl()
    import requests

    cache.mkdir(parents=True, exist_ok=True)
    result = {}
    for item in json.loads(lock.read_text(encoding="utf-8"))["assets"]:
        path = cache / item["name"]
        if not path.is_file():
            response = requests.get(item["url"], timeout=180)
            response.raise_for_status()
            path.write_bytes(response.content)
        if digest(path) != item["sha256"]:
            raise RuntimeError(f"Asset checksum mismatch: {path}")
        result[item["name"]] = path
    return result
