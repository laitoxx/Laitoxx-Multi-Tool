from __future__ import annotations

import json
import math
from urllib.parse import quote, urlencode

from .environment import get_json


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371008.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi, dlambda = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def wikipedia_nearby(latitude: float, longitude: float, radius: int = 2000, language: str = "en", limit: int = 30) -> list[dict]:
    params = {
        "action": "query", "format": "json", "generator": "geosearch", "ggscoord": f"{latitude}|{longitude}",
        "ggsradius": max(10, min(10000, int(radius))), "ggslimit": limit, "prop": "coordinates|pageimages|description",
        "piprop": "thumbnail", "pithumbsize": 240, "colimit": "max", "pilimit": "max",
    }
    data = get_json(f"https://{language}.wikipedia.org/w/api.php?" + urlencode(params))
    items = []
    for page in (data.get("query") or {}).get("pages", {}).values():
        coordinates = (page.get("coordinates") or [{}])[0]
        if "lat" not in coordinates:
            continue
        title = str(page.get("title", ""))
        items.append({
            "source": "wikipedia",
            "title": title,
            "description": str(page.get("description", ""))[:200],
            "latitude": coordinates["lat"],
            "longitude": coordinates["lon"],
            "distance": round(distance_m(latitude, longitude, coordinates["lat"], coordinates["lon"])),
            "thumbnail": (page.get("thumbnail") or {}).get("source", ""),
            "url": f"https://{language}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
        })
    return sorted(items, key=lambda item: item["distance"])


def commons_nearby(latitude: float, longitude: float, radius: int = 1000, limit: int = 40) -> list[dict]:
    params = {
        "action": "query", "format": "json", "generator": "geosearch", "ggsnamespace": 6,
        "ggscoord": f"{latitude}|{longitude}", "ggsradius": max(10, min(10000, int(radius))), "ggslimit": limit,
        "prop": "imageinfo|coordinates", "iiprop": "url|extmetadata", "iiurlwidth": 320,
        "iiextmetadatafilter": "DateTimeOriginal|ImageDescription", "colimit": "max",
    }
    data = get_json("https://commons.wikimedia.org/w/api.php?" + urlencode(params))
    items = []
    for page in (data.get("query") or {}).get("pages", {}).values():
        coordinates = (page.get("coordinates") or [{}])[0]
        info = (page.get("imageinfo") or [{}])[0]
        if "lat" not in coordinates or not info.get("thumburl"):
            continue
        meta = info.get("extmetadata") or {}
        items.append({
            "source": "commons",
            "title": str(page.get("title", "")).removeprefix("File:"),
            "description": str((meta.get("ImageDescription") or {}).get("value", ""))[:200],
            "taken": str((meta.get("DateTimeOriginal") or {}).get("value", ""))[:40],
            "latitude": coordinates["lat"],
            "longitude": coordinates["lon"],
            "distance": round(distance_m(latitude, longitude, coordinates["lat"], coordinates["lon"])),
            "thumbnail": info["thumburl"],
            "url": info.get("descriptionurl", ""),
        })
    return sorted(items, key=lambda item: item["distance"])


_PROFILES = {
    "auto": ("auto", "https://router.project-osrm.org/route/v1/driving/"),
    "pedestrian": ("pedestrian", "https://routing.openstreetmap.de/routed-foot/route/v1/foot/"),
    "bicycle": ("bicycle", "https://routing.openstreetmap.de/routed-bike/route/v1/bike/"),
}


def isochrone(latitude: float, longitude: float, minutes: list[int], profile: str = "auto") -> dict:
    costing = _PROFILES.get(profile, _PROFILES["auto"])[0]
    payload = {
        "locations": [{"lat": latitude, "lon": longitude}],
        "costing": costing,
        "contours": [{"time": max(1, min(120, int(value)))} for value in sorted(set(minutes))[:4]],
        "polygons": True,
        "denoise": 0.5,
        "generalize": 50,
    }
    data = get_json("https://valhalla1.openstreetmap.de/isochrone?json=" + quote(json.dumps(payload, separators=(",", ":"))), timeout=60)
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise RuntimeError(str(data.get("error", "Unexpected isochrone response"))[:200])
    return data


def route(first: tuple[float, float], second: tuple[float, float], profile: str = "auto") -> dict:
    base = _PROFILES.get(profile, _PROFILES["auto"])[1]
    coordinates = f"{first[1]:.6f},{first[0]:.6f};{second[1]:.6f},{second[0]:.6f}"
    data = get_json(base + coordinates + "?overview=full&geometries=geojson", timeout=40)
    routes = data.get("routes") or []
    if data.get("code") != "Ok" or not routes:
        raise RuntimeError(str(data.get("message") or data.get("code") or "No route found")[:200])
    best = routes[0]
    return {"duration_s": float(best["duration"]), "distance_m": float(best["distance"]), "geometry": best["geometry"]}


def feasibility(route_info: dict, available_minutes: float) -> dict:
    needed = route_info["duration_s"] / 60
    return {"needed_min": round(needed, 1), "available_min": round(available_minutes, 1),
            "possible": available_minutes >= needed, "margin_min": round(available_minutes - needed, 1)}
