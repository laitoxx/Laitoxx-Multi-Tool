from __future__ import annotations

import math
import re
from datetime import UTC, datetime, timedelta

from .horizon import destination

ZONE_OFFSETS = tuple(value / 2 for value in range(-24, 29)) + (5.75, 8.75, 12.75)
EDITORS = ("photoshop", "lightroom", "gimp", "affinity", "snapseed", "picsart", "pixelmator", "canva", "facetune", "luminar")


def finding(level: str, key: str, **params) -> dict:
    return {"level": level, "key": key, "params": params}


def gps_utc(gps: dict | None) -> datetime | None:
    stamp = (gps or {}).get("timestamp") or ""
    match = re.match(r"(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2}) UTC", stamp)
    if not match:
        return None
    try:
        return datetime(*(int(part) for part in match.groups()), tzinfo=UTC)
    except ValueError:
        return None


def resolve_time(context: dict) -> tuple[datetime | None, str, list[dict], float | None]:
    findings: list[dict] = []
    moment = context.get("datetime")
    satellite = gps_utc(context.get("gps"))
    offset = None
    if moment is not None and moment.tzinfo is not None:
        local = datetime.strptime(context["datetime_text"][:19].replace("-", ":"), "%Y:%m:%d %H:%M:%S")
        offset = round((local - moment.replace(tzinfo=None)).total_seconds() / 3600, 2)
        if satellite is not None and abs((moment - satellite).total_seconds()) > 300:
            findings.append(finding("warn", "af_time_mismatch", camera=moment.strftime("%Y-%m-%d %H:%M"),
                                    gps=satellite.strftime("%Y-%m-%d %H:%M")))
        elif satellite is not None:
            findings.append(finding("ok", "af_time_match"))
        return moment, "exif_offset", findings, offset
    if moment is not None and satellite is not None:
        delta = (moment.replace(tzinfo=None) - satellite.replace(tzinfo=None)).total_seconds()
        quarter = min(ZONE_OFFSETS, key=lambda value: abs(delta - value * 3600)) * 3600
        if abs(delta - quarter) <= 300:
            offset = quarter / 3600
            findings.append(finding("info", "af_offset_from_gps", offset=f"{offset:+g}"))
            return satellite, "gps", findings, offset
        findings.append(finding("warn", "af_clock_drift", minutes=round((delta - quarter) / 60)))
        return satellite, "gps", findings, None
    if moment is None and satellite is not None:
        return satellite, "gps", findings, None
    return moment, "local" if moment is not None else "", findings, None


def metadata_findings(context: dict, origin: dict | None, thumbnail: dict | None) -> list[dict]:
    exif = context.get("exif") or {}
    output = []
    software = str(exif.get("Software", "")).strip()
    if software and any(name in software.lower() for name in EDITORS):
        output.append(finding("warn", "af_edited_software", name=software[:60]))
    original, modified = str(exif.get("DateTimeOriginal", "")), str(exif.get("DateTime", ""))
    if original and modified and original[:16] != modified[:16]:
        output.append(finding("info", "af_modified_later", original=original[:19], modified=modified[:19]))
    moment = context.get("datetime")
    if moment is not None and moment.replace(tzinfo=None) > datetime.now() + timedelta(days=2):
        output.append(finding("bad", "af_future_date", value=context.get("datetime_text", "")))
    if origin:
        quality = origin.get("quality") or {}
        if str(exif.get("Make", "")).lower().startswith("apple") and quality.get("ijg_exact"):
            output.append(finding("warn", "af_resaved_original", quality=quality.get("quality")))
        if origin.get("stripped"):
            output.append(finding("info", "af_stripped"))
        top = (origin.get("hypotheses") or [{}])[0]
        if top.get("source") and top.get("score", 0) >= 3:
            output.append(finding("info", "af_origin", source=top["source"]))
    if thumbnail:
        if "aspect_changed" in thumbnail["findings"]:
            output.append(finding("bad", "af_thumb_cropped"))
        elif "content_changed" in thumbnail["findings"]:
            output.append(finding("bad", "af_thumb_edited"))
        else:
            output.append(finding("ok", "af_thumb_match"))
    if not context.get("gps"):
        output.append(finding("info", "af_no_gps"))
    if not context.get("datetime_text") and not gps_utc(context.get("gps")):
        output.append(finding("info", "af_no_time"))
    return output


def scene_findings(scene: dict | None, sun_altitude: float | None, weather: dict | None) -> list[dict]:
    if not scene:
        return []
    output = []
    if sun_altitude is not None:
        if sun_altitude < -6 and scene["looks_daylight"]:
            output.append(finding("bad", "af_daylight_at_night", sun=round(sun_altitude, 1)))
        elif sun_altitude > 8 and scene["looks_night"]:
            output.append(finding("warn", "af_dark_in_daytime", sun=round(sun_altitude, 1)))
        elif (sun_altitude < -6 and scene["looks_night"]) or (sun_altitude > 8 and scene["looks_daylight"]):
            output.append(finding("ok", "af_light_match", sun=round(sun_altitude, 1)))
    if weather:
        snow = weather.get("snow_depth_at_time_m")
        temperature = weather.get("temperature_at_time")
        cloud = weather.get("cloud_cover_at_time")
        if snow is not None:
            if scene["snow_like_share"] > 0.35 and snow < 0.01 and (temperature or 0) > 8:
                output.append(finding("warn", "af_snow_mismatch", temperature=temperature))
            elif snow >= 0.05 and scene["snow_like_share"] > 0.08:
                output.append(finding("ok", "af_snow_match", depth=round(snow * 100)))
        if cloud is not None and scene["blue_sky_share"] > 0.3 and cloud >= 95 and (sun_altitude or 0) > 5:
            output.append(finding("warn", "af_sky_mismatch", cloud=cloud))
    return output


def bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta = math.radians(lon2 - lon1)
    y = math.sin(delta) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(delta)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def view_cone(latitude: float, longitude: float, direction: float, hfov: float, length_m: float) -> list[list[float]]:
    points = [[latitude, longitude]]
    for step in range(9):
        angle = direction - hfov / 2 + hfov * step / 8
        points.append(list(destination(latitude, longitude, angle, length_m)))
    points.append([latitude, longitude])
    return points


def in_view(items: list[dict], latitude: float, longitude: float, direction: float, hfov: float, max_m: float) -> list[dict]:
    visible = []
    for item in items:
        if item.get("distance", 0) > max_m or item.get("distance", 0) < 15:
            continue
        angle = bearing(latitude, longitude, item["latitude"], item["longitude"])
        if abs((angle - direction + 180) % 360 - 180) <= hfov / 2:
            visible.append(item)
    return visible
