from __future__ import annotations

import html

from laitoxx.core.localization.i18n import translator

from .vector_icons import icon_color, svg_markup
from .web_map_page import AREA_COLORS


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


def area_payload(features: list[dict], center: tuple[float, float] | None, radius: int) -> dict:
    counts: dict[str, int] = {}
    payload = []
    for feature in features:
        category = feature.get("category", "building")
        counts[category] = counts.get(category, 0) + 1
        title = feature.get("name") or translator.get("geo_cat_" + category)
        meta = [part for part in (feature.get("kind", ""), feature.get("address", "")) if part]
        if feature.get("levels"):
            meta.append(translator.get("geo_levels", count=feature["levels"]))
        payload.append({
            "category": category,
            "geometry": feature["geometry"],
            "lat": feature.get("latitude"),
            "lon": feature.get("longitude"),
            "label": _esc(title),
            "popup": f"<b>{_esc(title)}</b><br><span class='leak-meta'>{_esc(translator.get('geo_cat_' + category))}"
            + "".join(f"<br>{_esc(part)}" for part in meta) + "</span>",
        })
    rows = [
        {"key": key, "label": _esc(translator.get("geo_cat_" + key)), "color": AREA_COLORS[key], "count": counts[key]}
        for key in AREA_COLORS
        if counts.get(key)
    ]
    return {
        "features": payload,
        "colors": AREA_COLORS,
        "center": {"lat": center[0], "lon": center[1]} if center else None,
        "radius": radius,
        "legend": {"title": _esc(translator.get("geo_legend_title", radius=radius)), "rows": rows},
    }


def info_rows(context: dict, accent: str) -> tuple[list[dict], str]:
    color = icon_color(accent).name()
    rows = []
    weather = context.get("weather") or {}
    if weather.get("temperature") is not None:
        text = translator.get(
            "geo_weather_line",
            temperature=weather["temperature"],
            kind=translator.get("geo_weather_" + weather.get("kind", "unknown")),
            wind=weather.get("wind", "?"),
        )
        rows.append({"icon": svg_markup("cloud", color), "text": _esc(text)})
    zone = context.get("timezone", "")
    if zone or context.get("local_time"):
        rows.append({"icon": svg_markup("clock", color), "text": _esc(f"{context.get('local_time', '')} {zone}".strip()), "clock": bool(zone)})
    currencies = context.get("currencies") or []
    if currencies:
        text = ", ".join(f"{item['code']} ({item.get('symbol') or item['code']}) {item.get('name', '')}".strip() for item in currencies)
        rows.append({"icon": svg_markup("wallet", color), "text": _esc(text)})
    if context.get("calling_code"):
        rows.append({"icon": svg_markup("phone", color), "text": _esc(context["calling_code"])})
    place = context.get("place") or {}
    location = ", ".join(part for part in (place.get("city", ""), context.get("country", "")) if part)
    if location:
        rows.append({"icon": svg_markup("globe", color), "text": _esc(location)})
    return rows, zone
