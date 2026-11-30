from __future__ import annotations

import re


def rgb(value, fallback=(24, 24, 24)):
    value = str(value or "").strip().lower()
    value = {"white": "#ffffff", "black": "#000000", "gray": "#808080", "grey": "#808080"}.get(value, value)
    if value.startswith("#"):
        raw = value[1:]
        if len(raw) in {3, 4}:
            raw = "".join(ch * 2 for ch in raw[:3])
        if len(raw) == 8:
            raw = raw[2:]
        if len(raw) == 6:
            try:
                return tuple(int(raw[i:i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                return fallback
    values = re.findall(r"[\d.]+", value)
    if value.startswith("rgb") and len(values) >= 3:
        try:
            return tuple(max(0, min(255, int(float(part)))) for part in values[:3])
        except ValueError:
            pass
    return fallback


def mix(first, second, amount):
    a, b = rgb(first), rgb(second)
    return "#" + "".join(f"{round(x * (1 - amount) + y * amount):02x}" for x, y in zip(a, b, strict=True))


def luminance(color):
    def linear(channel):
        channel /= 255
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
    r, g, b = map(linear, rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(first, second):
    a, b = sorted((luminance(first), luminance(second)))
    return (b + 0.05) / (a + 0.05)


def contrast_text(background):
    return max(("#171a1c", "#f8f8f2"), key=lambda color: contrast(color, background))


def migrate_palette(theme, defaults):
    data = dict(theme)
    window = data.get("window_bg_color", data.get("text_area_bg_color", defaults["window_bg_color"]))
    panel = data.get("panel_bg_color", data.get("sidebar_bg_color", window))
    primary = data.get("text_area_text_color", contrast_text(window))
    accent = data.get("accent_color", data.get("title_text_color", defaults["accent_color"]))
    derived = dict(
        window_bg_color=window, panel_bg_color=panel, glass_widget_bg_color=panel,
        text_area_bg_color=window, sidebar_bg_color=panel, text_area_text_color=primary,
        accent_color=accent, accent_dim_color=mix(accent, window, 0.3),
        text_secondary_color=mix(window, primary, 0.75),
        border_color=data.get("button_border_color", mix(window, primary, 0.25)),
        graph_canvas_bg_color=data.get("text_area_bg_color", window),
        graph_node_text_color=primary, graph_node_border_color=accent,
        graph_edge_high_color=data.get("success_color", defaults["success_color"]),
        graph_edge_medium_color=data.get("warning_color", defaults["warning_color"]),
        graph_edge_low_color=mix(window, primary, 0.65),
    )
    return {**defaults, **derived, **data, "schema_version": 2}
