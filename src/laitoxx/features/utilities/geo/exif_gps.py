from __future__ import annotations

import math
from fractions import Fraction

_GPS_IFD = 0x8825


def _number(value) -> float:
    if isinstance(value, (tuple, list)) and len(value) == 2:
        numerator, denominator = value
        return float(numerator) / float(denominator) if float(denominator) else 0.0
    if isinstance(value, str):
        text = value.strip()
        if "/" in text:
            numerator, _, denominator = text.partition("/")
            return float(numerator) / float(denominator) if float(denominator) else 0.0
        return float(text)
    return float(Fraction(value)) if not isinstance(value, float) else value


def _degrees(parts) -> float:
    if isinstance(parts, str):
        parts = parts.replace(",", " ").split()
    values = [_number(part) for part in parts]
    while len(values) < 3:
        values.append(0.0)
    return values[0] + values[1] / 60 + values[2] / 3600


def _valid(latitude: float, longitude: float) -> bool:
    return (
        math.isfinite(latitude) and math.isfinite(longitude) and -90 <= latitude <= 90 and -180 <= longitude <= 180
        and not (abs(latitude) < 1e-9 and abs(longitude) < 1e-9)
    )


def _result(latitude, longitude, altitude=None, timestamp="", direction=None) -> dict | None:
    if not _valid(latitude, longitude):
        return None
    return {
        "latitude": round(latitude, 7),
        "longitude": round(longitude, 7),
        "altitude": None if altitude is None else round(altitude, 1),
        "timestamp": timestamp,
        "direction": None if direction is None else round(direction, 1),
    }


def gps_from_pil(image) -> dict | None:
    try:
        exif = image.getexif()
        gps = dict(exif.get_ifd(_GPS_IFD)) if exif else {}
    except Exception:
        return None
    if not gps or 2 not in gps or 4 not in gps:
        return None
    try:
        latitude = _degrees(gps[2]) * (-1 if str(gps.get(1, "N")).upper().startswith("S") else 1)
        longitude = _degrees(gps[4]) * (-1 if str(gps.get(3, "E")).upper().startswith("W") else 1)
        altitude = None
        if 6 in gps:
            altitude = _number(gps[6]) * (-1 if gps.get(5) in (1, b"\x01") else 1)
        direction = _number(gps[17]) if 17 in gps else None
        timestamp = ""
        if 29 in gps:
            timestamp = str(gps[29]).replace(":", "-")
            if 7 in gps:
                hours, minutes, seconds = (_number(part) for part in gps[7])
                timestamp += f" {int(hours):02d}:{int(minutes):02d}:{int(seconds):02d} UTC"
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return _result(latitude, longitude, altitude, timestamp, direction)


def gps_from_path(path: str) -> dict | None:
    try:
        from PIL import Image

        with Image.open(path) as image:
            return gps_from_pil(image)
    except Exception:
        return None


def gps_from_metadata(metadata: dict) -> dict | None:
    def find(*names):
        for key, value in metadata.items():
            tail = str(key).rsplit(".", 1)[-1].rsplit(":", 1)[-1]
            if tail in names and value not in (None, ""):
                return value
        return None

    latitude_raw = find("GPSLatitude")
    longitude_raw = find("GPSLongitude")
    if latitude_raw is None or longitude_raw is None:
        return None
    try:
        latitude = _degrees(latitude_raw)
        longitude = _degrees(longitude_raw)
        if str(find("GPSLatitudeRef") or "N").upper().startswith("S"):
            latitude = -latitude
        if str(find("GPSLongitudeRef") or "E").upper().startswith("W"):
            longitude = -longitude
        altitude_raw = find("GPSAltitude")
        altitude = _number(altitude_raw) if altitude_raw is not None else None
        direction_raw = find("GPSImgDirection")
        direction = _number(direction_raw) if direction_raw is not None else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    timestamp = str(find("GPSDateStamp") or "")
    return _result(latitude, longitude, altitude, timestamp, direction)
