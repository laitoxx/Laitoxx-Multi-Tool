from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

RAD = math.pi / 180
_J1970 = 2440588
_J2000 = 2451545
_OBLIQUITY = RAD * 23.4397
_SUN_DISTANCE_KM = 149598000


def _utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def _days(moment: datetime) -> float:
    return _utc(moment).timestamp() / 86400 - 0.5 + _J1970 - _J2000


def _right_ascension(longitude: float, latitude: float) -> float:
    return math.atan2(math.sin(longitude) * math.cos(_OBLIQUITY) - math.tan(latitude) * math.sin(_OBLIQUITY), math.cos(longitude))


def _declination(longitude: float, latitude: float) -> float:
    return math.asin(math.sin(latitude) * math.cos(_OBLIQUITY) + math.cos(latitude) * math.sin(_OBLIQUITY) * math.sin(longitude))


def _sidereal(days: float, west_longitude: float) -> float:
    return RAD * (280.16 + 360.9856235 * days) - west_longitude


def _altitude(hour_angle: float, phi: float, declination: float) -> float:
    return math.asin(math.sin(phi) * math.sin(declination) + math.cos(phi) * math.cos(declination) * math.cos(hour_angle))


def _azimuth(hour_angle: float, phi: float, declination: float) -> float:
    return math.atan2(math.sin(hour_angle), math.cos(hour_angle) * math.sin(phi) - math.tan(declination) * math.cos(phi))


def _refraction(altitude: float) -> float:
    altitude = max(altitude, 0.0)
    return 0.0002967 / math.tan(altitude + 0.00312536 / (altitude + 0.08901179))


def sun_coordinates(moment: datetime) -> tuple[float, float]:
    days = _days(moment)
    anomaly = RAD * (357.5291 + 0.98560028 * days)
    center = RAD * (1.9148 * math.sin(anomaly) + 0.02 * math.sin(2 * anomaly) + 0.0003 * math.sin(3 * anomaly))
    longitude = anomaly + center + RAD * 102.9372 + math.pi
    return _right_ascension(longitude, 0), _declination(longitude, 0)


def moon_coordinates(moment: datetime) -> tuple[float, float, float]:
    days = _days(moment)
    mean_longitude = RAD * (218.316 + 13.176396 * days)
    anomaly = RAD * (134.963 + 13.064993 * days)
    node = RAD * (93.272 + 13.229350 * days)
    longitude = mean_longitude + RAD * 6.289 * math.sin(anomaly)
    latitude = RAD * 5.128 * math.sin(node)
    distance = 385001 - 20905 * math.cos(anomaly)
    return _right_ascension(longitude, latitude), _declination(longitude, latitude), distance


def compass(azimuth_from_south: float) -> float:
    return (math.degrees(azimuth_from_south) + 180) % 360


def body_position(ra: float, dec: float, moment: datetime, latitude: float, longitude: float) -> dict:
    days = _days(moment)
    phi = RAD * latitude
    hour_angle = _sidereal(days, RAD * -longitude) - ra
    altitude = _altitude(hour_angle, phi, dec)
    return {
        "altitude": math.degrees(altitude),
        "azimuth": compass(_azimuth(hour_angle, phi, dec)),
        "hour_angle": hour_angle,
    }


def sun_position(moment: datetime, latitude: float, longitude: float) -> dict:
    ra, dec = sun_coordinates(moment)
    position = body_position(ra, dec, moment, latitude, longitude)
    elevation = position["altitude"]
    position["shadow_ratio"] = 1 / math.tan(math.radians(elevation)) if elevation > 0.3 else None
    position["shadow_azimuth"] = (position["azimuth"] + 180) % 360
    return position


def elevation_from_shadow(object_height: float, shadow_length: float) -> float:
    if object_height <= 0 or shadow_length <= 0:
        raise ValueError("Object height and shadow length must be positive")
    return math.degrees(math.atan2(object_height, shadow_length))


def altitude_contour(ra: float, dec: float, moment: datetime, target_altitude: float, *, step: float = 1.0,
                     lat_step: float = 0.5) -> list[list[tuple[float, float]]]:
    days = _days(moment)
    sidereal_base = RAD * (280.16 + 360.9856235 * days)
    target = math.radians(target_altitude)
    latitudes = [-85 + index * lat_step for index in range(int(170 / lat_step) + 1)]
    columns: list[tuple[float, list[float]]] = []
    longitude = -180.0
    while longitude <= 180.0001:
        hour_angle = sidereal_base + RAD * longitude - ra
        crossings = []
        previous = None
        for lat in latitudes:
            value = _altitude(hour_angle, RAD * lat, dec) - target
            if previous is not None and (value == 0 or (value > 0) != (previous[1] > 0)):
                lat0, value0 = previous
                fraction = value0 / (value0 - value) if value0 != value else 0
                crossings.append(lat0 + (lat - lat0) * fraction)
            previous = (lat, value)
        columns.append((longitude, crossings))
        longitude += step
    branches: dict[int, list[list[tuple[float, float]]]] = {}
    for longitude, crossings in columns:
        for index, lat in enumerate(sorted(crossings)):
            segments = branches.setdefault(index, [[]])
            current = segments[-1]
            if current and abs(current[-1][1] - longitude) > step * 1.5:
                segments.append([])
                current = segments[-1]
            if current and abs(current[-1][0] - lat) > 12:
                segments.append([])
                current = segments[-1]
            current.append((round(lat, 4), round(longitude, 4)))
    return [segment for segments in branches.values() for segment in segments if len(segment) > 1]


def sun_altitude_curves(moment: datetime, elevation: float) -> list[list[tuple[float, float]]]:
    ra, dec = sun_coordinates(moment)
    return altitude_contour(ra, dec, moment, elevation)


def filter_by_azimuth(curves, moment: datetime, azimuth: float, tolerance: float = 10.0) -> list[tuple[float, float]]:
    ra, dec = sun_coordinates(moment)
    matches = []
    for curve in curves:
        for lat, lon in curve:
            value = body_position(ra, dec, moment, lat, lon)["azimuth"]
            if abs((value - azimuth + 180) % 360 - 180) <= tolerance:
                matches.append((lat, lon))
    return matches


def subsolar_point(moment: datetime) -> tuple[float, float]:
    ra, dec = sun_coordinates(moment)
    sidereal = math.degrees(RAD * (280.16 + 360.9856235 * _days(moment)))
    longitude = (math.degrees(ra) - sidereal + 540) % 360 - 180
    return math.degrees(dec), longitude


_PHASES = (
    (0.0, "new"), (0.0625, "waxing_crescent"), (0.1875, "first_quarter"), (0.3125, "waxing_gibbous"),
    (0.4375, "full"), (0.5625, "waning_gibbous"), (0.6875, "last_quarter"), (0.8125, "waning_crescent"),
    (0.9375, "new"),
)


def phase_name(phase: float) -> str:
    name = "new"
    for start, label in _PHASES:
        if phase >= start:
            name = label
    return name


def moon_illumination(moment: datetime) -> dict:
    sun_ra, sun_dec = sun_coordinates(moment)
    moon_ra, moon_dec, distance = moon_coordinates(moment)
    elongation = math.acos(
        math.sin(sun_dec) * math.sin(moon_dec) + math.cos(sun_dec) * math.cos(moon_dec) * math.cos(sun_ra - moon_ra)
    )
    inclination = math.atan2(_SUN_DISTANCE_KM * math.sin(elongation), distance - _SUN_DISTANCE_KM * math.cos(elongation))
    angle = math.atan2(
        math.cos(sun_dec) * math.sin(sun_ra - moon_ra),
        math.sin(sun_dec) * math.cos(moon_dec) - math.cos(sun_dec) * math.sin(moon_dec) * math.cos(sun_ra - moon_ra),
    )
    phase = 0.5 + 0.5 * inclination * (-1 if angle < 0 else 1) / math.pi
    return {"fraction": (1 + math.cos(inclination)) / 2, "phase": phase, "angle": angle, "name": phase_name(phase)}


def moon_position(moment: datetime, latitude: float, longitude: float) -> dict:
    ra, dec, distance = moon_coordinates(moment)
    position = body_position(ra, dec, moment, latitude, longitude)
    phi = RAD * latitude
    hour_angle = position["hour_angle"]
    parallactic = math.atan2(math.sin(hour_angle), math.tan(phi) * math.cos(dec) - math.sin(dec) * math.cos(hour_angle))
    altitude = math.radians(position["altitude"])
    position["altitude"] = math.degrees(altitude + _refraction(altitude))
    illumination = moon_illumination(moment)
    tilt = math.degrees(illumination["angle"] - parallactic)
    position.update({
        "distance_km": distance,
        "parallactic": math.degrees(parallactic),
        "bright_limb_tilt": (tilt + 180) % 360 - 180,
        **{key: illumination[key] for key in ("fraction", "phase", "name")},
    })
    return position


def tilt_by_latitude(moment: datetime, longitude: float, latitudes=None) -> list[dict]:
    rows = []
    for latitude in latitudes or range(-60, 61, 10):
        position = moon_position(moment, latitude, longitude)
        rows.append({"latitude": latitude, "tilt": position["bright_limb_tilt"], "altitude": position["altitude"]})
    return rows


def latitude_from_tilt(moment: datetime, longitude: float, observed_tilt: float, tolerance: float = 8.0) -> list[float]:
    matches = []
    for tenth in range(-700, 701, 5):
        latitude = tenth / 10
        position = moon_position(moment, latitude, longitude)
        if position["altitude"] < 0:
            continue
        if abs((position["bright_limb_tilt"] - observed_tilt + 180) % 360 - 180) <= tolerance:
            matches.append(latitude)
    return matches


def dates_with_phase(target_fraction: float, waxing: bool | None, start: datetime, days: int,
                     tolerance: float = 0.06) -> list[dict]:
    rows = []
    for offset in range(days + 1):
        moment = _utc(start) + timedelta(days=offset)
        illumination = moon_illumination(moment.replace(hour=21, minute=0, second=0, microsecond=0))
        is_waxing = illumination["phase"] < 0.5
        if abs(illumination["fraction"] - target_fraction) > tolerance:
            continue
        if waxing is not None and is_waxing != waxing:
            continue
        rows.append({"date": moment.date().isoformat(), "fraction": round(illumination["fraction"], 3),
                     "name": illumination["name"]})
    return rows


def parse_exif_datetime(value: str, offset: str = "") -> datetime | None:
    text = (value or "").strip().replace("\x00", "")
    for pattern in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            moment = datetime.strptime(text[:19], pattern)
            break
        except ValueError:
            continue
    else:
        return None
    offset = (offset or "").strip()
    if len(offset) >= 5 and offset[0] in "+-" and offset[1:3].isdigit():
        sign = 1 if offset[0] == "+" else -1
        delta = timedelta(hours=int(offset[1:3]), minutes=int(offset[4:6] or 0) if offset[3:4] == ":" else 0)
        return (moment - sign * delta).replace(tzinfo=UTC)
    return moment
