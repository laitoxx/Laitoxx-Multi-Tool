from __future__ import annotations

import math

DEFAULT_EQUIVALENT_MM = 26.0
FLOOR_HEIGHT_M = 3.0


def _number(value) -> float | None:
    if value is None:
        return None
    try:
        if isinstance(value, tuple) and len(value) == 2:
            return float(value[0]) / float(value[1]) if value[1] else None
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        try:
            text = str(value)
            if "/" in text:
                top, bottom = text.split("/", 1)
                return float(top) / float(bottom)
            return float(text)
        except (TypeError, ValueError, ZeroDivisionError):
            return None


def field_of_view(exif: dict, width: int, height: int) -> dict:
    equivalent = _number(exif.get("FocalLengthIn35mmFilm"))
    source = "exif_35mm"
    if not equivalent:
        focal = _number(exif.get("FocalLength"))
        model = str(exif.get("Model", "")).lower()
        if focal and focal < 12 and any(token in model for token in ("iphone", "pixel", "sm-", "galaxy", "redmi", "mi ", "huawei")):
            equivalent = focal * 6.0
            source = "phone_estimate"
        elif focal and focal >= 12:
            equivalent = focal * 1.5
            source = "apsc_estimate"
        else:
            equivalent = DEFAULT_EQUIVALENT_MM
            source = "default_phone"
    landscape = width >= height
    long_side, short_side = (36.0, 24.0)
    aspect = max(width, height) / max(1, min(width, height))
    short_side = long_side / aspect
    horizontal = 2 * math.degrees(math.atan(long_side / (2 * equivalent)))
    vertical = 2 * math.degrees(math.atan(short_side / (2 * equivalent)))
    if not landscape:
        horizontal, vertical = vertical, horizontal
    return {"equivalent_mm": round(equivalent, 1), "hfov": round(horizontal, 2), "vfov": round(vertical, 2), "source": source}


def angle_of_row(row: float, image_height: int, vfov: float) -> float:
    center = image_height / 2
    return math.degrees(math.atan((row - center) / center * math.tan(math.radians(vfov / 2))))


def height_from_dip(dip_degrees: float) -> float:
    arcminutes = max(0.0, dip_degrees) * 60
    return (arcminutes / 1.76) ** 2


def camera_height(horizon_row: float, image_height: int, vfov: float, pitch: float = 0.0) -> dict:
    dip = angle_of_row(horizon_row, image_height, vfov) + pitch
    height = height_from_dip(dip)
    low = height_from_dip(dip - 0.1)
    high = height_from_dip(dip + 0.1)
    return {
        "dip": round(dip, 3),
        "height_m": round(height, 1),
        "range_m": (round(low, 1), round(high, 1)),
        "floors": round(height / FLOOR_HEIGHT_M, 1),
        "valid": dip > 0,
    }


def horizon_distance_km(height_m: float) -> float:
    return 3.57 * math.sqrt(max(0.0, height_m))
