from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tarfile
import time
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import laitoxx.core.settings.network_manager  # noqa: E402,F401
from laitoxx.core.settings.network_manager import new_session  # noqa: E402

USER_AGENT = "Laitoxx-Multi-Tool/3.0 (+https://github.com/laitoxx/Laitoxx-Multi-Tool; test sample fetcher)"
EXIFTOOL_MAKES = ("Apple", "Google", "Samsung", "DJI", "Xiaomi", "Huawei", "GoPro")
IANARE_FILES = ("DSCN0010", "DSCN0012", "DSCN0021", "DSCN0025", "DSCN0027", "DSCN0029", "DSCN0038", "DSCN0040", "DSCN0042")
COMMONS_PLACES = (
    (55.7539, 37.6208, "moscow"), (48.8584, 2.2945, "paris"), (35.6586, 139.7454, "tokyo"),
    (40.7484, -73.9857, "new_york"), (59.9398, 30.3146, "saint_petersburg"), (-33.8568, 151.2153, "sydney"),
    (64.1466, -21.9426, "reykjavik"), (46.5480, 7.9800, "alps"),
)
CATEGORY_SETS = (
    ("Category:Android screenshots", "screenshot", "android", 8),
    ("Category:Screenshots of Android apps", "screenshot", "android", 6),
    ("Category:IOS screenshots", "screenshot", "ios", 8),
    ("Category:IOS settings screenshots", "screenshot", "ios", 6),
    ("Category:Milky Way Galaxy and a place on Earth", "stars", "", 8),
    ("Category:Star trails", "stars", "", 4),
    ("Category:Night sky", "stars", "", 6),
)
_DIRECTION = re.compile(r"\((\d{1,3}) degrees\)")


def _session():
    session = new_session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def _get(session, url: str, timeout: int = 120, attempts: int = 3):
    for attempt in range(attempts):
        try:
            return session.get(url, timeout=timeout)
        except Exception as error:
            if attempt == attempts - 1:
                print(f"failed {url}: {error}")
                return None
            time.sleep(3 * (attempt + 1))
    return None


def fetch_exiftool(target: Path, makes) -> list[dict]:
    entries = []
    folder = target / "exiftool"
    folder.mkdir(parents=True, exist_ok=True)
    with _session() as session:
        for make in makes:
            response = _get(session, f"https://exiftool.org/{make}.tar.gz")
            if response is None or response.status_code != 200:
                print(f"skip exiftool {make}")
                continue
            with tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz") as archive:
                for member in archive.getmembers():
                    if not member.isfile() or not member.name.lower().endswith(".jpg"):
                        continue
                    name = Path(member.name).name
                    data = archive.extractfile(member).read()
                    (folder / name).write_bytes(data)
                    entries.append({"file": f"exiftool/{name}", "source": "exiftool", "make": make,
                                    "license": "ExifTool sample repository (metadata only, main image replaced)",
                                    "placeholder_pixels": True})
            print(f"exiftool {make}: {sum(entry['make'] == make for entry in entries)} files")
    return entries


def fetch_ianare(target: Path) -> list[dict]:
    folder = target / "ianare"
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    with _session() as session:
        for name in IANARE_FILES:
            url = f"https://raw.githubusercontent.com/ianare/exif-samples/master/jpg/gps/{name}.jpg"
            response = _get(session, url, 60)
            if response is not None and response.status_code == 200:
                (folder / f"{name}.jpg").write_bytes(response.content)
                entries.append({"file": f"ianare/{name}.jpg", "source": "ianare/exif-samples", "license": "MIT (repository)"})
    print(f"ianare: {len(entries)} files")
    return entries


def _metadata(info: dict) -> dict:
    return {item["name"]: item["value"] for item in info.get("metadata") or [] if isinstance(item, dict)}


def _gps_value(meta: dict, key: str):
    value = meta.get(key)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def fetch_commons(target: Path, per_place: int) -> list[dict]:
    folder = target / "commons"
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    with _session() as session:
        for latitude, longitude, place in COMMONS_PLACES:
            params = {
                "action": "query", "format": "json", "generator": "geosearch", "ggsnamespace": 6,
                "ggscoord": f"{latitude}|{longitude}", "ggsradius": 1500, "ggslimit": 50,
                "prop": "imageinfo|coordinates", "iiprop": "url|size|metadata|mime|extmetadata",
                "iiextmetadatafilter": "LicenseShortName|Artist", "colimit": "max",
            }
            listing = _get(session, "https://commons.wikimedia.org/w/api.php?" + urlencode(params), 60)
            if listing is None or listing.status_code != 200:
                continue
            data = listing.json()
            taken = 0
            for page in sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda item: item.get("title", "")):
                if taken >= per_place:
                    break
                info = (page.get("imageinfo") or [{}])[0]
                meta = _metadata(info)
                if info.get("mime") != "image/jpeg" or "GPSLatitude" not in meta or "DateTimeOriginal" not in meta:
                    continue
                if not 200_000 < int(info.get("size", 0)) < 6_000_000:
                    continue
                response = _get(session, info["url"])
                if response is None or response.status_code != 200:
                    continue
                safe = re.sub(r"[^A-Za-z0-9._-]+", "_", page["title"].removeprefix("File:"))[:90]
                name = f"{place}_{safe}"
                if not name.lower().endswith((".jpg", ".jpeg")):
                    name += ".jpg"
                (folder / name).write_bytes(response.content)
                extended = info.get("extmetadata") or {}
                direction = _DIRECTION.search(page["title"])
                entries.append({
                    "file": f"commons/{name}",
                    "source": "wikimedia_commons",
                    "title": page["title"],
                    "url": info.get("descriptionurl", ""),
                    "license": (extended.get("LicenseShortName") or {}).get("value", ""),
                    "artist": re.sub(r"<[^>]+>", "", (extended.get("Artist") or {}).get("value", ""))[:120],
                    "truth": {
                        "latitude": _gps_value(meta, "GPSLatitude"),
                        "longitude": _gps_value(meta, "GPSLongitude"),
                        "direction_from_title": int(direction.group(1)) if direction else None,
                        "place": place,
                    },
                })
                taken += 1
                time.sleep(0.5)
            print(f"commons {place}: {taken} files")
    return entries


def _category_files(session, category: str) -> list[dict]:
    params = {
        "action": "query", "format": "json", "generator": "categorymembers", "gcmtitle": category,
        "gcmtype": "file", "gcmlimit": 80, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
        "iiextmetadatafilter": "LicenseShortName|Artist",
    }
    listing = _get(session, "https://commons.wikimedia.org/w/api.php?" + urlencode(params), 60)
    if listing is None or listing.status_code != 200:
        return []
    pages = (listing.json().get("query") or {}).get("pages", {}).values()
    return sorted(pages, key=lambda item: item.get("title", ""))


def _accept(kind: str, info: dict) -> bool:
    width, height, size = int(info.get("width", 0)), int(info.get("height", 0)), int(info.get("size", 0))
    if kind == "screenshot":
        return info.get("mime") in {"image/png", "image/jpeg"} and 480 <= min(width, height) <= 1600 and max(width, height) >= 1.6 * min(width, height)
    return info.get("mime") == "image/jpeg" and 150_000 < size < 9_000_000 and min(width, height) >= 800


def fetch_categories(target: Path) -> list[dict]:
    folder = target / "categories"
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    seen = set()
    with _session() as session:
        for category, kind, platform, limit in CATEGORY_SETS:
            taken = 0
            for page in _category_files(session, category):
                if taken >= limit:
                    break
                info = (page.get("imageinfo") or [{}])[0]
                if page["title"] in seen or not _accept(kind, info):
                    continue
                response = _get(session, info["url"])
                if response is None or response.status_code != 200:
                    continue
                seen.add(page["title"])
                extension = Path(page["title"]).suffix.lower() or ".jpg"
                name = f"item_{len(entries):03d}{extension}"
                (folder / name).write_bytes(response.content)
                extended = info.get("extmetadata") or {}
                entries.append({
                    "file": f"categories/{name}",
                    "source": "wikimedia_commons_category",
                    "category": category,
                    "title": page["title"],
                    "url": info.get("descriptionurl", ""),
                    "license": (extended.get("LicenseShortName") or {}).get("value", ""),
                    "truth": {"kind": kind, "platform": platform},
                })
                taken += 1
                time.sleep(0.5)
            print(f"{category}: {taken} files")
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description="Download a test set of photos with real metadata")
    parser.add_argument("--target", default=str(ROOT / "cache" / "photo_samples"))
    parser.add_argument("--per-place", type=int, default=4)
    parser.add_argument("--makes", default=",".join(EXIFTOOL_MAKES))
    parser.add_argument("--only", choices=("all", "categories"), default="all")
    args = parser.parse_args()
    target = Path(args.target)
    target.mkdir(parents=True, exist_ok=True)
    manifest = target / "manifest.json"
    entries = []
    if args.only == "categories" and manifest.exists():
        entries = [entry for entry in json.loads(manifest.read_text(encoding="utf-8")) if entry["source"] != "wikimedia_commons_category"]
    else:
        entries += fetch_exiftool(target, [make for make in args.makes.split(",") if make])
        entries += fetch_ianare(target)
        entries += fetch_commons(target, args.per_place)
    entries += fetch_categories(target)
    manifest.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(entries)} samples in {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
