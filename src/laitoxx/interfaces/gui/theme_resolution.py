from __future__ import annotations

from laitoxx.core.settings.app_settings import settings
from laitoxx.core.settings.theme import normalize_theme
from laitoxx.core.settings.theme_palette import contrast_text, rgb
from laitoxx.core.settings.visual_effects import effect_enabled

STYLE_MODES = {
    "glass": "Glass",
    "metallic": "Metallic",
    "glitch": "Glitch",
    "solid": "Solid",
}


_rgb = rgb


def _mix(first: str, second: str, amount: float, alpha: float = 1.0) -> str:
    a, b = _rgb(first), _rgb(second)
    rgb = tuple(round(a[i] * (1.0 - amount) + b[i] * amount) for i in range(3))
    return f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {alpha:.3f})"


_contrast_text = contrast_text


def _derive_semantic_tokens(data: dict) -> None:

    window = data.get("window_bg_color", data.get("text_area_bg_color", "rgba(10,10,10,0.96)"))
    panel = data.get("panel_bg_color", data.get("sidebar_bg_color", window))
    field = data.get("text_area_bg_color", window)
    accent = data.get("accent_color", data.get("title_text_color", "#ffffff"))
    neutral = _contrast_text(window)
    primary = data.get("semantic_text_primary_color", data.get("text_area_text_color", neutral))
    secondary = data.get("semantic_text_secondary_color", data.get("text_secondary_color", _mix(window, primary, 0.72)))
    muted = data.get("semantic_text_muted_color", _mix(window, primary, 0.50))

    defaults = dict(
        surface_base_color=window,
        surface_glass_color=data.get("sidebar_bg_color", panel),
        surface_raised_color=panel,
        surface_input_color=field,


        surface_work_color=field,
        surface_overlay_color=window,
        surface_hover_color=data.get("button_hover_bg_color", panel),
        surface_pressed_color=data.get("button_pressed_bg_color", panel),
        text_primary_color=primary,
        text_secondary_color=secondary,
        text_muted_color=muted,
        border_subtle_color=_mix(window, primary, 0.18, 0.72),
        border_strong_color=_mix(window, primary, 0.30, 0.82),
        accent_soft_color=_mix(panel, accent, 0.18, 0.92),
        accent_hover_color=data.get("button_hover_bg_color", accent),
        accent_text_color=_contrast_text(accent),
        success_color=data.get("success_color", accent),
        warning_color=data.get("warning_color", accent),
        danger_color=data.get("danger_color", accent),
    )


    for key, value in defaults.items():
        data.setdefault(key, value)


    data["text_secondary_color"] = secondary


def _apply_style_mode(data: dict) -> None:
    mode = data.get("style_mode", "glass")


    profiles = {
        "glass": dict(radius_delta=0, edge_width=1, edge_style="solid", material="glass"),
        "metallic": dict(radius_delta=-5, edge_width=1, edge_style="solid", material="metallic"),
        "glitch": dict(radius_delta=-8, edge_width=2, edge_style="solid", material="glitch"),
        "solid": dict(radius_delta=-3, edge_width=1, edge_style="solid", material="solid"),
    }
    data.update(profiles.get(mode, profiles["glass"]))


def resolved_theme(theme: dict | None = None) -> dict:

    data = normalize_theme(theme)
    data.setdefault("font_family", settings.font_family)
    data.setdefault("code_font_family", settings.code_font_family)
    data.setdefault("font_size", settings.font_size)
    data.setdefault("style_mode", settings.style_mode)
    _derive_semantic_tokens(data)
    _apply_style_mode(data)
    if not effect_enabled("surface_gradients") and data["material"] == "metallic":
        data["material"] = "solid"
    if settings.performance_mode:
        data.update(material="solid", edge_width=1, edge_style="solid")

        for key, value in tuple(data.items()):
            if isinstance(value, str) and (key.startswith("surface_") or "bg_color" in key):
                if value.startswith("rgb"):
                    r, g, b = _rgb(value)
                    data[key] = f"#{r:02x}{g:02x}{b:02x}"
    return data
