from __future__ import annotations

import math
import threading
import time

from laitoxx.core.settings.network_manager import new_session

from .environment import USER_AGENT

EARTH_RADIUS_M = 6371008.8
REFRACTION = 0.13
DEM_URL = "https://api.opentopodata.org/v1/{dataset}"
_LOCK = threading.Lock()
_NEXT = 0.0
_CACHE: dict[tuple[float, float, str], float] = {}


def destination(latitude: float, longitude: float, bearing: float, distance_m: float) -> tuple[float, float]:
    angular = distance_m / EARTH_RADIUS_M
    theta = math.radians(bearing)
    phi1, lambda1 = math.radians(latitude), math.radians(longitude)
    phi2 = math.asin(math.sin(phi1) * math.cos(angular) + math.cos(phi1) * math.sin(angular) * math.cos(theta))
    lambda2 = lambda1 + math.atan2(math.sin(theta) * math.sin(angular) * math.cos(phi1),
                                   math.cos(angular) - math.sin(phi1) * math.sin(phi2))
    return math.degrees(phi2), (math.degrees(lambda2) + 540) % 360 - 180


def elevations(points: list[tuple[float, float]], *, dataset: str = "srtm30m", cancelled=None, progress=None) -> list[float | None]:
    global _NEXT
    keys = [(round(lat, 5), round(lon, 5), dataset) for lat, lon in points]
    missing = [key for key in dict.fromkeys(keys) if key not in _CACHE]
    batches = [missing[index : index + 100] for index in range(0, len(missing), 100)]
    with new_session() as session:
        session.headers.update({"User-Agent": USER_AGENT})
        for number, batch in enumerate(batches):
            if cancelled and cancelled():
                raise RuntimeError("Cancelled")
            with _LOCK:
                wait = _NEXT - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                locations = "|".join(f"{lat},{lon}" for lat, lon, _ in batch)
                try:
                    response = session.post(DEM_URL.format(dataset=dataset), data={"locations": locations}, timeout=60)
                finally:
                    _NEXT = time.monotonic() + 1.1
            if response.status_code == 429:
                raise RuntimeError("OpenTopoData rate limit reached; wait a minute and try again")
            if response.status_code != 200:
                raise RuntimeError(f"OpenTopoData: HTTP {response.status_code}")
            for key, item in zip(batch, response.json().get("results", []), strict=False):
                _CACHE[key] = item.get("elevation")
            if progress:
                progress(int((number + 1) / max(1, len(batches)) * 100))
    return [_CACHE.get(key) for key in keys]


def apparent_angle(height_difference: float, distance_m: float) -> float:
    drop = distance_m * distance_m / (2 * EARTH_RADIUS_M) * (1 - REFRACTION)
    return math.degrees(math.atan2(height_difference - drop, distance_m))


def horizon_profile(latitude: float, longitude: float, heading: float, hfov: float, *, max_km: float = 30.0,
                    samples: int = 22, observer_height: float = 1.7, dataset: str = "srtm30m",
                    cancelled=None, progress=None) -> dict:
    rays = max(24, min(72, int(hfov / 1.2)))
    span = min(360.0, hfov * 1.15)
    azimuths = [heading - span / 2 + span * index / (rays - 1) for index in range(rays)]
    distances = [150 * (max_km * 1000 / 150) ** (index / (samples - 1)) for index in range(samples)]
    points = [(latitude, longitude)]
    for azimuth in azimuths:
        points.extend(destination(latitude, longitude, azimuth, distance) for distance in distances)
    heights = elevations(points, dataset=dataset, cancelled=cancelled, progress=progress)
    ground = heights[0]
    if ground is None:
        raise RuntimeError("No elevation data at the observer point")
    eye = ground + observer_height
    angles = []
    for ray in range(rays):
        best = -90.0
        for sample, distance in enumerate(distances):
            value = heights[1 + ray * samples + sample]
            if value is not None:
                best = max(best, apparent_angle(value - eye, distance))
        angles.append(round(best, 3))
    return {"azimuths": [round(value % 360, 3) for value in azimuths], "relative": [round(value - heading, 3) for value in azimuths],
            "angles": angles, "ground": ground, "eye": eye, "dataset": dataset}
