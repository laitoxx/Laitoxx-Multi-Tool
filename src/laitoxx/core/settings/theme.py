from __future__ import annotations

import json
import os

from .paths import BUNDLED_THEMES_DIR, DEFAULT_THEME_FILE, THEMES_DIR
from .theme_palette import migrate_palette

DEFAULT_THEME: dict = {
    "danger_color": "#f48b99",
    "warning_color": "#e6b96b",
    "success_color": "#69d6b0",
    "glass_widget_bg_color": "rgba(20, 21, 33, 0.92)",
    "button_bg_color": "rgba(37, 36, 54, 0.90)",
    "button_hover_bg_color": "rgba(58, 51, 82, 0.95)",
    "button_pressed_bg_color": "rgba(73, 61, 100, 0.96)",
    "button_border_color": "rgba(167, 139, 250, 0.16)",
    "button_text_color": "white",
    "text_area_bg_color": "rgba(13, 15, 24, 0.92)",
    "text_area_border_color": "rgba(167, 139, 250, 0.18)",
    "text_area_text_color": "#ebe8f6",
    "sidebar_bg_color": "rgba(20, 21, 33, 0.94)",
    "title_text_color": "white",
    "scrollbar_handle_color": "rgba(255, 255, 255, 0.4)",
    "scrollbar_handle_hover_color": "rgba(255, 255, 255, 0.6)",
    "plugin_canvas_bg_color": "#2d3436",

    "accent_color": "#a78bfa",
    "accent_dim_color": "#7c5ac4",
    "window_bg_color": "rgba(17, 19, 30, 0.96)",
    "panel_bg_color": "rgba(29, 29, 44, 0.92)",
    "border_color": "rgba(167, 139, 250, 0.22)",
    "text_secondary_color": "#a9a3bd",

    "graph_canvas_bg_color": "#0e1118",
    "graph_node_border_color": "#ffffff",
    "graph_node_text_color": "#ffffff",
    "graph_node_ip_color": "#1971c2",
    "graph_node_domain_color": "#087f5b",
    "graph_node_url_color": "#0b7285",
    "graph_node_asn_color": "#e67700",
    "graph_node_prefix_color": "#d9480f",
    "graph_node_service_color": "#c2410c",
    "graph_node_service_group_color": "#9a3412",
    "graph_node_cpe_color": "#862e9c",
    "graph_node_cve_color": "#c92a2a",
    "graph_node_organization_color": "#2b8a3e",
    "graph_node_dns_record_color": "#495057",
    "graph_edge_high_color": "#3ddc97",
    "graph_edge_medium_color": "#e9c46a",
    "graph_edge_low_color": "#6c757d",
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
