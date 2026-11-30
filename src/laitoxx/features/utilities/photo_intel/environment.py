from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlencode

from laitoxx.core.settings.network_manager import new_session

USER_AGENT = "Laitoxx-Multi-Tool/3.0 (+https://github.com/laitoxx/Laitoxx-Multi-Tool; photo geolocation)"
_HOURLY = "temperature_2m,cloud_cover,wind_speed_10m,wind_direction_10m,snow_depth,precipitation,weather_code"


def get_json(url: str, timeout: float = 30):
    with new_session() as session:
        session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        response = session.get(url, timeout=timeout)
    if response.status_code != 200:
        detail = ""
        try:
            detail = str(response.json().get("reason", ""))[:160]
        except ValueError:
            pass
        raise RuntimeError(f"HTTP {response.status_code} {detail}".strip())
    return response.json()


def _series(data: dict) -> list[dict]:
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    rows = []
    for index, stamp in enumerate(times):
        row = {"time": stamp}
        for key, values in hourly.items():
            if key != "time" and index < len(values):
                row[key] = values[index]
        rows.append(row)
    return rows


def hourly_weather(latitude: float, longitude: float, start: date, end: date) -> dict:
    if (end - start).days > 92:
        raise ValueError("The date range is limited to 92 days")
    params = {"latitude": f"{latitude:.4f}", "longitude": f"{longitude:.4f}", "start_date": start.isoformat(),
              "end_date": end.isoformat(), "hourly": _HOURLY, "timezone": "UTC", "wind_speed_unit": "kmh"}
    recent = (datetime.now(UTC).date() - end).days < 6
    base = "https://api.open-meteo.com/v1/forecast?" if recent else "https://archive-api.open-meteo.com/v1/archive?"
    data = get_json(base + urlencode(params))
    return {"source": "Open-Meteo " + ("forecast" if recent else "ERA5 archive"), "rows": _series(data),
            "elevation": data.get("elevation")}


def angle_difference(first: float, second: float) -> float:
    return abs((first - second + 180) % 360 - 180)


def wind_matches(rows: list[dict], flag_direction: float, tolerance: float = 35.0, min_speed: float = 3.0) -> list[dict]:
    matches = []
    for row in rows:
        source = row.get("wind_direction_10m")
        speed = row.get("wind_speed_10m")
        if source is None or speed is None:
            continue
        downwind = (float(source) + 180) % 360
        difference = angle_difference(downwind, flag_direction)
        matches.append({**row, "downwind": downwind, "difference": round(difference, 1),
                        "match": difference <= tolerance and float(speed) >= min_speed})
    return matches


def summarize_days(rows: list[dict], key: str = "match") -> list[dict]:
    days: dict[str, dict] = {}
    for row in rows:
        day = str(row["time"])[:10]
        entry = days.setdefault(day, {"date": day, "hours": 0, "matches": 0})
        entry["hours"] += 1
        entry["matches"] += 1 if row.get(key) else 0
    return list(days.values())


def snow_and_clouds(rows: list[dict], moment: datetime | None) -> dict:
    if not rows:
        return {}
    chosen = rows
    if moment is not None:
        target = moment.astimezone(UTC).strftime("%Y-%m-%dT%H:00")
        chosen = [row for row in rows if row["time"] == target] or rows
    snow = [row.get("snow_depth") for row in rows if row.get("snow_depth") is not None]
    cloud = [row.get("cloud_cover") for row in chosen if row.get("cloud_cover") is not None]
    return {
        "snow_depth_max_m": max(snow) if snow else None,
        "snow_depth_at_time_m": chosen[0].get("snow_depth") if chosen else None,
        "cloud_cover_at_time": cloud[0] if cloud else None,
        "temperature_at_time": chosen[0].get("temperature_2m") if chosen else None,
        "precipitation_at_time": chosen[0].get("precipitation") if chosen else None,
    }


def sea_levels(latitude: float, longitude: float, start: date, end: date) -> dict:
    params = {"latitude": f"{latitude:.4f}", "longitude": f"{longitude:.4f}", "start_date": start.isoformat(),
              "end_date": end.isoformat(), "hourly": "sea_level_height_msl", "timezone": "UTC"}
    data = get_json("https://marine-api.open-meteo.com/v1/marine?" + urlencode(params))
    rows = [row for row in _series(data) if row.get("sea_level_height_msl") is not None]
    if not rows:
        raise RuntimeError("No sea level data for this point; choose a point on the open coast")
    return {"source": "Open-Meteo Marine", "rows": rows}


def tide_windows(rows: list[dict], level: str) -> list[dict]:
    values = [float(row["sea_level_height_msl"]) for row in rows]
    low, high = min(values), max(values)
    span = high - low or 1.0
    bands = {"low": (0.0, 0.33), "mid": (0.33, 0.66), "high": (0.66, 1.01)}
    lower, upper = bands.get(level, (0.0, 1.01))
    output = []
    for row, value in zip(rows, values, strict=True):
        share = (value - low) / span
        output.append({**row, "share": round(share, 2), "match": lower <= share < upper})
    return output


def gibs_layer(kind: str, day: date) -> dict:
    layers = {
        "truecolor": ("MODIS_Terra_CorrectedReflectance_TrueColor", "jpg", 9),
        "truecolor_aqua": ("MODIS_Aqua_CorrectedReflectance_TrueColor", "jpg", 9),
        "viirs": ("VIIRS_SNPP_CorrectedReflectance_TrueColor", "jpg", 9),
        "snow": ("MODIS_Terra_NDSI_Snow_Cover", "png", 8),
    }
    name, extension, level = layers[kind]
    url = (f"https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/{name}/default/{day.isoformat()}/"
           f"GoogleMapsCompatible_Level{level}/{{z}}/{{y}}/{{x}}.{extension}")
    return {"url": url, "opacity": 0.75, "maxNativeZoom": level, "attribution": "NASA EOSDIS GIBS"}


def date_window(center: date | None, days: int) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    middle = center or today
    start = middle - timedelta(days=days)
    end = min(middle + timedelta(days=days), today)
    return start, end


def timezone_name(latitude: float, longitude: float) -> str:
    params = {"latitude": f"{latitude:.4f}", "longitude": f"{longitude:.4f}", "timezone": "auto", "current": "temperature_2m"}
    data = get_json("https://api.open-meteo.com/v1/forecast?" + urlencode(params), timeout=20)
    return str(data.get("timezone") or "")


def offset_hours(zone: str, local: datetime) -> float | None:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        offset = local.replace(tzinfo=ZoneInfo(zone)).utcoffset()
    except (ZoneInfoNotFoundError, ValueError):
        return None
    return None if offset is None else offset.total_seconds() / 3600
