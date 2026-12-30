from __future__ import annotations

import json
import os

from .paths import BUNDLED_THEMES_DIR, DEFAULT_THEME_FILE, THEMES_DIR
from .theme_palette import migrate_palette

DEFAULT_THEME: dict = {
    "danger_color": "#f7879a",
    "warning_color": "#e9bd6c",
    "success_color": "#66d9b0",
    "glass_widget_bg_color": "rgba(23, 24, 36, 0.94)",
    "button_bg_color": "rgba(38, 40, 53, 0.94)",
    "button_hover_bg_color": "rgba(56, 52, 84, 0.97)",
    "button_pressed_bg_color": "rgba(72, 65, 109, 0.98)",
    "button_border_color": "rgba(74, 75, 87, 0.70)",
    "button_text_color": "#ebe9f5",
    "text_area_bg_color": "rgba(13, 14, 22, 0.94)",
    "text_area_border_color": "rgba(69, 71, 83, 0.80)",
    "text_area_text_color": "#ebe9f5",
    "sidebar_bg_color": "rgba(23, 24, 36, 0.95)",
    "title_text_color": "#ebe9f5",
    "scrollbar_handle_color": "rgba(116, 115, 126, 0.55)",
    "scrollbar_handle_hover_color": "rgba(167, 139, 250, 0.80)",
    "plugin_canvas_bg_color": "#0d0e16",
    "accent_color": "#a78bfa",
    "accent_dim_color": "#7a67b7",
    "window_bg_color": "rgba(18, 19, 28, 0.96)",
    "panel_bg_color": "rgba(28, 30, 43, 0.95)",
    "border_color": "rgba(91, 79, 136, 0.45)",
    "text_secondary_color": "#aba7c0",
    "graph_canvas_bg_color": "#0d0e16",
    "graph_node_border_color": "#b4b2bd",
    "graph_node_text_color": "#ffffff",
    "graph_node_ip_color": "#3476c7",
    "graph_node_domain_color": "#1c826e",
    "graph_node_url_color": "#1c7e9c",
    "graph_node_asn_color": "#9d6821",
    "graph_node_prefix_color": "#b9562e",
    "graph_node_service_color": "#b4583f",
    "graph_node_service_group_color": "#915140",
    "graph_node_cpe_color": "#904bbf",
    "graph_node_cve_color": "#cb3c56",
    "graph_node_organization_color": "#458248",
    "graph_node_dns_record_color": "#646980",
    "graph_edge_high_color": "#66d9b0",
    "graph_edge_medium_color": "#e9bd6c",
    "graph_edge_low_color": "#7e7e88",
    "border_radius": 10,
}


def list_themes() -> list[tuple[str, str]]:

    os.makedirs(THEMES_DIR, exist_ok=True)
    themes = []
    seen: set[str] = set()
    for directory in (THEMES_DIR, BUNDLED_THEMES_DIR):
        if not os.path.isdir(directory):
            continue
        for fname in sorted(os.listdir(directory)):
            if not fname.lower().endswith(".json") or fname.lower() in seen:
                continue
            seen.add(fname.lower())
            name = os.path.splitext(fname)[0].replace("_", " ").title()
            themes.append((name, os.path.join(directory, fname)))
    return themes


def load_theme(filepath: str) -> dict | None:
    try:
        if os.path.exists(filepath):
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)
                if not isinstance(data, dict):
                    return None
                return normalize_theme(data)
    except (OSError, json.JSONDecodeError):
        pass
    return None


def save_theme(filepath: str, theme_data: dict):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(normalize_theme(theme_data), f, indent=4)


def save_theme_to_resources(name: str, theme_data: dict) -> str:

    os.makedirs(THEMES_DIR, exist_ok=True)
    safe_name = name.strip().replace(" ", "_").lower() or "custom"
    filepath = os.path.join(THEMES_DIR, f"{safe_name}.json")
    save_theme(filepath, theme_data)
    return filepath


def load_default_theme() -> dict:
    data = load_theme(DEFAULT_THEME_FILE)
    base = DEFAULT_THEME.copy()
    if data:
        base.update(data)
    return base


def normalize_theme(theme: dict | None = None) -> dict:
    data = dict(theme or {})
    for key, default in DEFAULT_THEME.items():
        if key.endswith("color") and (not isinstance(data.get(key, default), str) or not data.get(key, default)):
            data.pop(key, None)
    try:
        data["border_radius"] = max(0, min(40, int(data.get("border_radius", DEFAULT_THEME["border_radius"]))))
    except (TypeError, ValueError):
        data["border_radius"] = DEFAULT_THEME["border_radius"]
    return migrate_palette(data, DEFAULT_THEME)
