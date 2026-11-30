from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from PIL import Image

from . import astro, environment
from .auto_checks import finding, in_view, metadata_findings, resolve_time, scene_findings, view_cone
from .exif_info import photo_context

STEPS = ("extract", "screen", "stars", "authenticity", "origin", "thumbnail", "time", "place", "terrain", "sun", "weather", "scene", "nearby")


def _step(report: dict, name: str, function, progress=None, cancelled=None):
    if cancelled and cancelled():
        raise RuntimeError("Cancelled")
    if progress:
        progress(name)
    started = time.perf_counter()
    try:
        return function()
    except Exception as error:
        report["issues"].append({"step": name, "message": str(error)[:200]})
        return None
    finally:
        report["timing"][name] = round(time.perf_counter() - started, 2)


def run_auto(path: str, *, network: bool = True, cancelled=None, progress=None, language: str = "en") -> dict:
    report: dict = {"path": path, "facts": {}, "findings": [], "overlays": [], "nearby": [], "issues": [], "timing": {}}
    context = _step(report, "extract", lambda: photo_context(path), progress, cancelled)
    if context is None:
        return report
    facts = report["facts"]
    gps = context.get("gps")
    facts.update({
        "camera": context.get("camera", ""), "software": str((context.get("exif") or {}).get("Software", ""))[:80],
        "datetime_text": context.get("datetime_text", ""), "offset": context.get("offset", ""),
        "gps": gps, "fov": context.get("fov"), "size": [context.get("width"), context.get("height")],
        "format": context.get("format", ""),
    })
    with Image.open(path) as image:
        image.load()
        picture = image.copy()
    placeholder = min(picture.size) < 200
    facts["placeholder_pixels"] = placeholder
    from .auto_screen import analyze_screen, star_findings

    screen = _step(report, "screen", lambda: analyze_screen(picture, context, path, network=network), progress, cancelled)
    screenshot = bool(screen and screen["screen"]["is_screenshot"])
    if screen:
        facts.update(screen=screen["screen"], statusbar=screen["statusbar"], screen_local=screen["local"])
        report["findings"] += screen["findings"]
    if not placeholder:
        from .stars import detect_stars

        stars = _step(report, "stars", lambda: detect_stars(picture), progress, cancelled)
        if stars:
            facts["stars"] = {key: value for key, value in stars.items() if key != "stats"}
            if not screenshot:
                report["findings"] += star_findings(stars)
    from .authenticity import classify_image

    facts["authenticity"] = _step(report, "authenticity", lambda: classify_image(picture), progress, cancelled)
    authenticity = facts["authenticity"]
    if authenticity and not screenshot:
        confidence = round(authenticity["confidence"] * 100)
        if authenticity["verdict"] == "insufficient":
            report["findings"].append(finding("info", "af_model_no_data"))
        else:
            if authenticity.get("low_resolution"):
                report["findings"].append(finding("info", "af_model_low_res"))
            if authenticity["verdict"] == "photo":
                report["findings"].append(finding("ok", "af_authenticity", verdict="photo", confidence=confidence))
            elif context.get("camera"):
                report["findings"].append(finding("warn", "af_model_disagrees", verdict=authenticity["verdict"], confidence=confidence))
            else:
                report["findings"].append(finding("bad", "af_authenticity", verdict=authenticity["verdict"], confidence=confidence))
    origin = None
    if (context.get("format") or "").upper() in {"JPEG", "MPO"}:
        from .jpeg_origin import fingerprint

        def origin_job():
            with open(path, "rb") as handle:
                return fingerprint(handle.read(), context.get("exif"))

        origin = _step(report, "origin", origin_job, progress, cancelled)
        facts["origin"] = origin and {"hypotheses": origin["hypotheses"][:3], "quality": origin["quality"]}
    thumbnail = None
    if context.get("exif_bytes"):
        from .thumbnail import compare, extract_thumbnail

        data = extract_thumbnail(context["exif_bytes"])
        if data:
            thumbnail = _step(report, "thumbnail", lambda: compare(picture, data), progress, cancelled)
            if thumbnail:
                facts["thumbnail"] = {key: thumbnail[key] for key in ("findings", "mean_difference", "ratio_delta")}
    if placeholder and thumbnail:
        thumbnail = None
    report["findings"] += metadata_findings(context, origin, thumbnail)
    utc, source, time_findings, offset = resolve_time(context)
    report["findings"] += time_findings
    if source == "local":
        utc = None
    facts.update(utc=utc.isoformat() if utc else None, utc_source=source, camera_offset=offset)
    if not network or not gps:
        _summarize(report)
        return report
    latitude, longitude = gps["latitude"], gps["longitude"]

    def place_job():
        from ..geo.context import reverse_geocode

        return reverse_geocode(latitude, longitude, language)

    place = _step(report, "place", place_job, progress, cancelled)
    if place:
        facts["place"] = place
        report["findings"].append(finding("info", "af_place", value=place.get("display_name", "")[:160]))
    zone = _step(report, "time", lambda: environment.timezone_name(latitude, longitude), progress, cancelled)
    local = context.get("datetime")
    if zone and local is not None:
        local_naive = local.replace(tzinfo=None) + (timedelta(hours=offset) if offset is not None and local.tzinfo else timedelta())
        zone_offset = environment.offset_hours(zone, local_naive)
        facts.update(timezone=zone, zone_offset=zone_offset)
        if zone_offset is not None:
            if offset is None and utc is None:
                utc = (local_naive - timedelta(hours=zone_offset)).replace(tzinfo=UTC)
                facts.update(utc=utc.isoformat(), utc_source="timezone")
                report["findings"].append(finding("info", "af_utc_from_location", zone=zone, offset=f"{zone_offset:+g}"))
            elif offset is not None and abs(offset - zone_offset) >= 1:
                report["findings"].append(finding("warn", "af_zone_mismatch", camera=f"{offset:+g}", location=f"{zone_offset:+g}", zone=zone))
            elif offset is not None:
                report["findings"].append(finding("ok", "af_zone_match", zone=zone))
    if gps.get("altitude") is not None:
        from .horizon import elevations

        ground = _step(report, "terrain", lambda: elevations([(latitude, longitude)])[0], progress, cancelled)
        if ground is not None:
            difference = gps["altitude"] - ground
            facts.update(ground=ground, above_ground=round(difference, 1))
            if difference > 25:
                report["findings"].append(finding("info", "af_above_ground", meters=round(difference)))
            elif difference < -40:
                report["findings"].append(finding("warn", "af_altitude_conflict", gps=round(gps["altitude"]), ground=round(ground)))
            else:
                report["findings"].append(finding("ok", "af_altitude_match"))
    sun_altitude = None
    weather = None
    if utc is not None:
        sun = astro.sun_position(utc, latitude, longitude)
        sun_altitude = sun["altitude"]
        facts["sun"] = {key: round(sun[key], 1) for key in ("altitude", "azimuth", "shadow_azimuth")}
        if sun_altitude > 0:
            from .horizon import destination

            report["overlays"].append({"type": "polyline", "kind": "shadow", "points": [
                [latitude, longitude], list(destination(latitude, longitude, sun["shadow_azimuth"], 120))]})
        else:
            moon = astro.moon_position(utc, latitude, longitude)
            facts["moon"] = {"name": moon["name"], "fraction": round(moon["fraction"], 2), "altitude": round(moon["altitude"], 1)}
        if (datetime.now(UTC) - utc).days >= 0:
            def weather_job():
                day = utc.date()
                rows = environment.hourly_weather(latitude, longitude, day, day)["rows"]
                return environment.snow_and_clouds(rows, utc)

            weather = _step(report, "weather", weather_job, progress, cancelled)
            facts["weather"] = weather
    if not placeholder and not screenshot:
        from .scene import describe_scene

        scene = _step(report, "scene", lambda: describe_scene(picture), progress, cancelled)
        facts["scene"] = scene
        report["findings"] += scene_findings(scene, sun_altitude, weather)
    direction = gps.get("direction")
    hfov = (context.get("fov") or {}).get("hfov", 65.0)
    if direction is not None:
        report["overlays"].append({"type": "polygon", "kind": "cone", "points": view_cone(latitude, longitude, direction, hfov, 600)})

    def nearby_job():
        from .nearby import wikipedia_nearby

        return wikipedia_nearby(latitude, longitude, 3000, language, 40)

    items = _step(report, "nearby", nearby_job, progress, cancelled) or []
    report["nearby"] = items[:12]
    if direction is not None and items:
        visible = in_view(items, latitude, longitude, direction, hfov, 3000)[:5]
        facts["in_view"] = [item["title"] for item in visible]
        if visible:
            report["findings"].append(finding("info", "af_in_view", names=", ".join(item["title"] for item in visible)))
    _summarize(report)
    return report


def _summarize(report: dict) -> None:
    order = {"bad": 0, "warn": 1, "ok": 2, "info": 3}
    report["findings"].sort(key=lambda item: order.get(item["level"], 9))
    counts = {level: sum(item["level"] == level for item in report["findings"]) for level in order}
    report["summary"] = counts
