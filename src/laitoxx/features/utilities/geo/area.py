from __future__ import annotations

import threading
import time
from collections import Counter, OrderedDict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from laitoxx.core.settings.network_manager import new_session

OVERPASS_URLS = (
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
)
USER_AGENT = "Laitoxx-Multi-Tool/3.0 (+https://github.com/laitoxx/Laitoxx-Multi-Tool; area context)"
CATEGORIES = (
    "residential", "commercial", "cafe", "shop", "education", "health", "religious", "park", "transport", "building",
)
_RESIDENTIAL = {
    "residential", "apartments", "house", "detached", "terrace", "dormitory", "semidetached_house", "bungalow",
    "flats", "cabin", "farm", "hut",
}
_COMMERCIAL = {"commercial", "retail", "office", "industrial", "warehouse", "hotel", "supermarket", "kiosk"}
_EDUCATION = {"school", "university", "college", "kindergarten", "library"}
_HEALTH = {"hospital", "clinic", "pharmacy", "doctors", "dentist", "veterinary"}
_CAFE = {"cafe", "restaurant", "fast_food", "bar", "pub", "food_court", "ice_cream", "biergarten"}
_RELIGIOUS = {"place_of_worship", "church", "mosque", "cathedral", "chapel", "temple", "synagogue", "monastery"}
_TRANSPORT = {"parking", "fuel", "bus_station", "taxi", "bicycle_parking", "car_wash", "charging_station", "train_station"}
_PARK_LANDUSE = {"grass", "forest", "recreation_ground", "meadow", "village_green", "cemetery"}
_LOCK = threading.Lock()
_CACHE: OrderedDict[tuple, list[dict]] = OrderedDict()
_NEXT_REQUEST = 0.0


def classify(tags: dict) -> str:
    amenity = tags.get("amenity", "")
    building = tags.get("building", "")
    if amenity in _CAFE:
        return "cafe"
    if tags.get("shop") or amenity == "marketplace":
        return "shop"
    if amenity in _EDUCATION or building in _EDUCATION:
        return "education"
    if amenity in _HEALTH or building == "hospital" or tags.get("healthcare"):
        return "health"
    if amenity in _RELIGIOUS or building in _RELIGIOUS:
        return "religious"
    if tags.get("leisure") or tags.get("landuse") in _PARK_LANDUSE:
        return "park"
    if amenity in _TRANSPORT or building in {"garage", "garages", "parking", "train_station"} or tags.get("public_transport"):
        return "transport"
    if building in _RESIDENTIAL or tags.get("landuse") == "residential":
        return "residential"
    if building in _COMMERCIAL or amenity in {"bank", "post_office", "townhall", "courthouse", "police"}:
        return "commercial"
    if amenity:
        return "commercial"
    return "building"


def _kind(tags: dict) -> str:
    for key in ("amenity", "shop", "leisure", "tourism", "healthcare", "landuse", "building"):
        value = tags.get(key)
        if value and value != "yes":
            return f"{key}={value}"
    return "building" if tags.get("building") else ""


def _query(latitude: float, longitude: float, radius: int) -> str:
    around = f"around:{radius},{latitude:.6f},{longitude:.6f}"
    return (
        "[out:json][timeout:60];("
        f'way({around})["building"];'
        f'node({around})["amenity"];'
        f'way({around})["amenity"];'
        f'node({around})["shop"];'
        f'way({around})["leisure"];'
        f'way({around})["landuse"~"^(grass|forest|recreation_ground|meadow|village_green|cemetery)$"];'
        ");out geom 900;"
    )


def _feature(element: dict) -> dict | None:
    tags = element.get("tags") or {}
    category = classify(tags)
    base = {
        "category": category,
        "name": str(tags.get("name") or tags.get("addr:housenumber") or "")[:120],
        "kind": _kind(tags),
        "address": " ".join(part for part in (tags.get("addr:street", ""), tags.get("addr:housenumber", "")) if part)[:120],
        "levels": str(tags.get("building:levels", ""))[:8],
    }
    if element.get("type") == "node" and "lat" in element:
        return {**base, "geometry": {"type": "Point", "coordinates": [element["lon"], element["lat"]]},
                "latitude": element["lat"], "longitude": element["lon"]}
    points = element.get("geometry") or []
    if len(points) < 3:
        return None
    ring = [[point["lon"], point["lat"]] for point in points if "lat" in point and "lon" in point]
    if len(ring) < 3:
        return None
    if ring[0] != ring[-1]:
        if tags.get("building") or tags.get("landuse") or tags.get("leisure") or tags.get("amenity"):
            ring.append(ring[0])
        else:
            return None
    latitude = sum(point[1] for point in ring[:-1]) / (len(ring) - 1)
    longitude = sum(point[0] for point in ring[:-1]) / (len(ring) - 1)
    return {**base, "geometry": {"type": "Polygon", "coordinates": [ring]}, "latitude": latitude, "longitude": longitude}


def _fetch(url: str, query: str, timeout: float, stop: threading.Event):
    with new_session() as session:
        session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        response = session.post(url, data={"data": query}, timeout=timeout)
    if stop.is_set():
        return None
    if response.status_code != 200:
        raise RuntimeError(f"{url.split('/')[2]}: HTTP {response.status_code}")
    data = response.json()
    if not isinstance(data, dict) or "elements" not in data:
        raise RuntimeError(f"{url.split('/')[2]}: unexpected response")
    if data.get("remark") and not data["elements"]:
        raise RuntimeError(f"{url.split('/')[2]}: {str(data['remark'])[:120]}")
    return data


def _race(query: str, timeout: float, cancelled) -> dict:
    stop = threading.Event()
    errors: list[str] = []
    pool = ThreadPoolExecutor(max_workers=len(OVERPASS_URLS), thread_name_prefix="overpass")
    futures = [pool.submit(_fetch, url, query, timeout, stop) for url in OVERPASS_URLS]
    try:
        pending = set(futures)
        while pending:
            if cancelled and cancelled():
                break
            done, pending = wait(pending, timeout=0.25, return_when=FIRST_COMPLETED)
            for future in done:
                try:
                    data = future.result()
                except Exception as error:
                    errors.append(str(error)[:160])
                    continue
                if data is not None:
                    return data
    finally:
        stop.set()
        pool.shutdown(wait=False, cancel_futures=True)
    raise RuntimeError("Overpass unavailable: " + "; ".join(errors[:4]))


def nearby_features(latitude: float, longitude: float, radius: int = 200, *, cancelled=None, timeout: float = 75) -> list[dict]:
    global _NEXT_REQUEST
    radius = max(50, min(800, int(radius)))
    key = (round(latitude, 4), round(longitude, 4), radius)
    with _LOCK:
        cached = _CACHE.get(key)
        if cached is not None:
            _CACHE.move_to_end(key)
            return [dict(item) for item in cached]
        wait = _NEXT_REQUEST - time.monotonic()
        _NEXT_REQUEST = max(time.monotonic(), _NEXT_REQUEST) + 1.0
    if wait > 0:
        time.sleep(wait)
    if cancelled and cancelled():
        return []
    query = _query(latitude, longitude, radius)
    try:
        data = _race(query, timeout, cancelled)
    except RuntimeError:
        if cancelled and cancelled():
            return []
        time.sleep(3)
        data = _race(query, timeout, cancelled)
    features = []
    seen = set()
    for element in data.get("elements", []):
        identity = (element.get("type"), element.get("id"))
        if identity in seen:
            continue
        seen.add(identity)
        feature = _feature(element)
        if feature is not None:
            features.append(feature)
    order = {name: index for index, name in enumerate(CATEGORIES)}
    features.sort(key=lambda item: (item["geometry"]["type"] == "Point", order.get(item["category"], 99)))
    with _LOCK:
        _CACHE[key] = features
        while len(_CACHE) > 24:
            _CACHE.popitem(last=False)
    return [dict(item) for item in features]


def summarize(features: list[dict]) -> dict[str, int]:
    counts = Counter(item["category"] for item in features)
    return {category: counts[category] for category in CATEGORIES if counts.get(category)}
