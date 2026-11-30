DEFAULT_EFFECTS = {
    "enabled": True,
    "icon_motion": True,
    "hover_glow": True,
    "click_ripple": True,
    "focus_pulse": True,
    "tab_slide": True,
    "entrance_fade": True,
    "surface_gradients": True,
    "shadows": True,
    "background_blur": True,
    "graph_motion": True,
    "graph_glow": True,
}


def normalize_effects(value):
    source = value if isinstance(value, dict) else {}
    return {key: source[key] if type(source.get(key)) is bool else default for key, default in DEFAULT_EFFECTS.items()}


def effect_enabled(name):
    from .app_settings import settings


    values = settings._data.get("visual_effects", {})
    if not isinstance(values, dict):
        values = {}
    return (
        not settings.performance_mode
        and values.get("enabled", True) is not False
        and values.get(name, DEFAULT_EFFECTS.get(name, False)) is True
    )
