from __future__ import annotations

import math
import time
from datetime import UTC, datetime, timedelta

import numpy as np

from laitoxx.core.settings.network_manager import new_session
from laitoxx.core.settings.paths import CACHE_DIR

from .astro import sun_coordinates, sun_position
from .environment import USER_AGENT

EARTH_RADIUS_KM = 6378.137
_FLATTENING = 1 / 298.257223563
_GROUPS = {
    "stations": "https://celestrak.org/NORAD/elements/gp.php?GROUP=stations&FORMAT=tle",
    "visual": "https://celestrak.org/NORAD/elements/gp.php?GROUP=visual&FORMAT=tle",
    "starlink": "https://celestrak.org/NORAD/elements/gp.php?GROUP=starlink&FORMAT=tle",
}
_MEMORY: dict[str, tuple[float, list]] = {}


def _cache_file(group: str):
    return CACHE_DIR / "tle" / f"{group}.tle"


def _parse(text: str) -> list[tuple[str, str, str]]:
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    records = []
    for index in range(0, len(lines) - 2, 3):
        name, first, second = lines[index : index + 3]
        if first.startswith("1 ") and second.startswith("2 "):
            records.append((name.strip(), first, second))
    return records


def load_group(group: str, max_age_hours: float = 6.0) -> list[tuple[str, str, str]]:
    cached = _MEMORY.get(group)
    if cached and time.time() - cached[0] < max_age_hours * 3600:
        return cached[1]
    path = _cache_file(group)
    if path.exists() and time.time() - path.stat().st_mtime < max_age_hours * 3600:
        records = _parse(path.read_text(encoding="utf-8"))
        if records:
            _MEMORY[group] = (time.time(), records)
            return records
    with new_session() as session:
        session.headers.update({"User-Agent": USER_AGENT})
        response = session.get(_GROUPS[group], timeout=60)
    if response.status_code != 200 or "1 " not in response.text:
        if path.exists():
            records = _parse(path.read_text(encoding="utf-8"))
            if records:
                return records
        if response.status_code == 403:
            raise RuntimeError("CelesTrak temporarily refuses repeated downloads of the same group; try again in 2 hours")
        raise RuntimeError(f"CelesTrak: HTTP {response.status_code}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(response.text, encoding="utf-8")
    records = _parse(response.text)
    _MEMORY[group] = (time.time(), records)
    return records


def recent_starlink(launches: int = 4) -> list[tuple[str, str, str]]:
    records = load_group("starlink")
    designators = sorted({record[1][9:14].strip() for record in records if record[1][9:14].strip()}, reverse=True)
    chosen = set(designators[:launches])
    return [record for record in records if record[1][9:14].strip() in chosen]


def _julian(moment: datetime) -> tuple[float, float]:
    from sgp4.api import jday

    moment = moment.astimezone(UTC)
    return jday(moment.year, moment.month, moment.day, moment.hour, moment.minute, moment.second + moment.microsecond / 1e6)


def _gmst(jd: float, fraction: float) -> float:
    t = ((jd - 2451545.0) + fraction) / 36525.0
    seconds = 67310.54841 + (876600 * 3600 + 8640184.812866) * t + 0.093104 * t * t - 6.2e-6 * t ** 3
    return math.radians((seconds % 86400) / 240.0)


def _observer_ecef(latitude: float, longitude: float, height_km: float = 0.0) -> np.ndarray:
    phi, lam = math.radians(latitude), math.radians(longitude)
    e2 = _FLATTENING * (2 - _FLATTENING)
    n = EARTH_RADIUS_KM / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    return np.array([
        (n + height_km) * math.cos(phi) * math.cos(lam),
        (n + height_km) * math.cos(phi) * math.sin(lam),
        (n * (1 - e2) + height_km) * math.sin(phi),
    ])


def _teme_to_ecef(positions: np.ndarray, theta: float) -> np.ndarray:
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    x, y, z = positions[..., 0], positions[..., 1], positions[..., 2]
    return np.stack([cos_t * x + sin_t * y, -sin_t * x + cos_t * y, z], axis=-1)


def _look_angles(ecef: np.ndarray, latitude: float, longitude: float) -> tuple[np.ndarray, np.ndarray]:
    phi, lam = math.radians(latitude), math.radians(longitude)
    delta = ecef - _observer_ecef(latitude, longitude)
    south = math.sin(phi) * math.cos(lam) * delta[..., 0] + math.sin(phi) * math.sin(lam) * delta[..., 1] - math.cos(phi) * delta[..., 2]
    east = -math.sin(lam) * delta[..., 0] + math.cos(lam) * delta[..., 1]
    up = math.cos(phi) * math.cos(lam) * delta[..., 0] + math.cos(phi) * math.sin(lam) * delta[..., 1] + math.sin(phi) * delta[..., 2]
    rng = np.sqrt(south ** 2 + east ** 2 + up ** 2)
    elevation = np.degrees(np.arcsin(np.clip(up / np.maximum(rng, 1e-9), -1, 1)))
    azimuth = (np.degrees(np.arctan2(east, -south)) + 360) % 360
    return elevation, azimuth


def _sunlit(teme: np.ndarray, moment: datetime) -> np.ndarray:
    ra, dec = sun_coordinates(moment)
    sun = np.array([math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)])
    along = teme @ sun
    perpendicular = np.linalg.norm(teme - np.outer(along, sun) if teme.ndim == 2 else teme - along * sun, axis=-1)
    return (along > 0) | (perpendicular > EARTH_RADIUS_KM)


def _subpoint(ecef: np.ndarray) -> tuple[float, float]:
    x, y, z = ecef
    longitude = math.degrees(math.atan2(y, x))
    latitude = math.degrees(math.atan2(z, math.hypot(x, y)))
    return latitude, longitude


def _array(records):
    from sgp4.api import Satrec, SatrecArray

    satellites = [Satrec.twoline2rv(first, second) for _, first, second in records]
    return SatrecArray(satellites), satellites


def _epoch_age_days(satellite, moment: datetime) -> float:
    jd, fraction = _julian(moment)
    return (jd + fraction) - (satellite.jdsatepoch + satellite.jdsatepochF)


def visible_passes(latitude: float, longitude: float, moment: datetime, *, window_minutes: int = 30,
                   step_seconds: int = 30, groups=("stations", "visual"), min_elevation: float = 10.0,
                   starlink_launches: int = 4) -> dict:
    records = []
    seen = set()
    candidates = [record for group in groups for record in load_group(group)]
    if starlink_launches:
        candidates += recent_starlink(starlink_launches)
    for record in candidates:
        if record[2][2:7] not in seen:
            seen.add(record[2][2:7])
            records.append(record)
    array, satellites = _array(records)
    start = moment.astimezone(UTC) - timedelta(minutes=window_minutes)
    steps = int(2 * window_minutes * 60 / step_seconds) + 1
    times = [start + timedelta(seconds=step_seconds * index) for index in range(steps)]
    julian = np.array([_julian(item) for item in times])
    errors, positions, _velocity = array.sgp4(np.ascontiguousarray(julian[:, 0]), np.ascontiguousarray(julian[:, 1]))
    found: dict[int, dict] = {}
    for column, moment_item in enumerate(times):
        observer_sun = sun_position(moment_item, latitude, longitude)["altitude"]
        theta = _gmst(julian[column, 0], julian[column, 1])
        teme = positions[:, column, :]
        ecef = _teme_to_ecef(teme, theta)
        elevation, azimuth = _look_angles(ecef, latitude, longitude)
        lit = _sunlit(teme, moment_item)
        valid = (errors[:, column] == 0) & (elevation >= min_elevation)
        for index in np.nonzero(valid)[0]:
            entry = found.setdefault(int(index), {"name": records[index][0], "track": [], "max_elevation": -90.0})
            visible = bool(lit[index]) and observer_sun < -4
            entry["track"].append({"time": moment_item.isoformat(), "elevation": round(float(elevation[index]), 1),
                                   "azimuth": round(float(azimuth[index]), 1), "visible": visible})
            if elevation[index] > entry["max_elevation"]:
                entry.update(max_elevation=round(float(elevation[index]), 1), max_time=moment_item.isoformat(),
                             max_azimuth=round(float(azimuth[index]), 1))
    passes = []
    for index, entry in found.items():
        entry["naked_eye"] = any(point["visible"] for point in entry["track"])
        entry["tle_age_days"] = round(_epoch_age_days(satellites[index], moment), 1)
        entry["starlink"] = entry["name"].upper().startswith("STARLINK")
        passes.append(entry)
    passes.sort(key=lambda item: (not item["naked_eye"], -item["max_elevation"]))
    return {"passes": passes, "satellites": len(records), "observer_dark": sun_position(moment, latitude, longitude)["altitude"] < -4}


def footprint_radius_km(altitude_km: float, min_elevation: float = 10.0) -> float:
    elevation = math.radians(min_elevation)
    ratio = EARTH_RADIUS_KM / (EARTH_RADIUS_KM + altitude_km)
    central = math.acos(ratio * math.cos(elevation)) - elevation
    return EARTH_RADIUS_KM * central


def ground_tracks(moment: datetime, *, names: tuple[str, ...] = ("ISS (ZARYA)",), include_recent_starlink: bool = True,
                  minutes: int = 12, step_seconds: int = 30, max_starlink_groups: int = 6) -> list[dict]:
    records = [record for record in load_group("stations") if record[0] in names]
    if include_recent_starlink:
        launches: dict[str, tuple] = {}
        for record in recent_starlink(max_starlink_groups):
            launches.setdefault(record[1][9:14].strip(), record)
        records += list(launches.values())
    if not records:
        return []
    array, satellites = _array(records)
    start = moment.astimezone(UTC) - timedelta(minutes=minutes)
    times = [start + timedelta(seconds=step_seconds * index) for index in range(int(2 * minutes * 60 / step_seconds) + 1)]
    julian = np.array([_julian(item) for item in times])
    errors, positions, _velocity = array.sgp4(np.ascontiguousarray(julian[:, 0]), np.ascontiguousarray(julian[:, 1]))
    tracks = []
    middle = len(times) // 2
    for index, record in enumerate(records):
        points = []
        for column in range(len(times)):
            if errors[index, column]:
                continue
            theta = _gmst(julian[column, 0], julian[column, 1])
            points.append(_subpoint(_teme_to_ecef(positions[index, column], theta)))
        if not points:
            continue
        altitude = float(np.linalg.norm(positions[index, middle])) - EARTH_RADIUS_KM
        theta = _gmst(julian[middle, 0], julian[middle, 1])
        center = _subpoint(_teme_to_ecef(positions[index, middle], theta))
        tracks.append({
            "name": record[0] if not record[0].upper().startswith("STARLINK") else f"Starlink {record[1][9:14].strip()}",
            "points": points,
            "center": center,
            "altitude_km": round(altitude),
            "footprint_km": round(footprint_radius_km(altitude)),
            "tle_age_days": round(_epoch_age_days(satellites[index], moment), 1),
        })
    return tracks
