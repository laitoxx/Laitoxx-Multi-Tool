from __future__ import annotations

import colorsys

from PyQt6.QtCore import (
    Qt,
    QTimer,
)
from PyQt6.QtGui import (
    QColor,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QScrollArea,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.paths import BUNDLED_THEMES_DIR
from laitoxx.core.settings.theme import DEFAULT_THEME, load_theme, save_theme_to_resources
from laitoxx.interfaces.gui.design_system import build_workspace_qss, resolved_theme
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.theme_widgets import (
    _AlphaBar,
    _build_dialog_ss,
    _ColorHistory,
    _ContrastBadge,
    _EyedropperOverlay,
    _generate_palette,
    _HueSatWheel,
    _palette_to_theme,
    _parse_color,
    _PreviewPane,
    _SwatchLabel,
    _to_css,
    _wcag_autofix,
)

_BG = "rgba(10, 7, 22, 0.97)"

_PANEL = "#0f0c1e"

_PANEL2 = "#130f26"

_BORDER = "rgba(192, 132, 252, 0.25)"

_ACCENT = "#c084fc"

_ACCENT2 = "#f472b6"

_TEXT = "#f1f0ff"

_TEXT_DIM = "#6b6580"

_NON_COLOR_KEYS = {"schema_version", "style_mode", "font_family", "code_font_family", "font_size", "radius_delta", "edge_width", "edge_style", "material"}

_GROUPS: dict[str, list[str]] = {
    "te_group_buttons": [
        "button_bg_color",
        "button_hover_bg_color",
        "button_pressed_bg_color",
        "button_border_color",
        "button_text_color",
    ],
    "te_group_text_area": [
        "text_area_bg_color",
        "text_area_border_color",
        "text_area_text_color",
    ],
    "te_group_panels": [
        "sidebar_bg_color",
        "title_text_color",
        "plugin_canvas_bg_color",
    ],
    "te_group_scrollbar": [
        "scrollbar_handle_color",
        "scrollbar_handle_hover_color",
    ],
    "te_group_windows": [
        "accent_color",
        "accent_dim_color",
        "window_bg_color",
        "panel_bg_color",
        "border_color",
        "text_secondary_color",
    ],
    "te_group_graph": [
        "graph_canvas_bg_color",
        "graph_node_border_color",
        "graph_node_text_color",
        "graph_node_ip_color",
        "graph_node_domain_color",
        "graph_node_url_color",
        "graph_node_asn_color",
        "graph_node_prefix_color",
        "graph_node_service_color",
        "graph_node_service_group_color",
        "graph_node_cpe_color",
        "graph_node_cve_color",
        "graph_node_organization_color",
        "graph_node_dns_record_color",
        "graph_edge_high_color",
        "graph_edge_medium_color",
        "graph_edge_low_color",
    ],
}

def _bundled_presets() -> dict[str, dict]:
    # I read the bundled files, so a preset always matches the theme with the same name.
    presets = {}
    for path in sorted(BUNDLED_THEMES_DIR.glob("*.json")):
        theme = load_theme(str(path))
        if theme:
            presets[path.stem.replace("_", " ").title()] = theme
    return presets


PRESETS: dict[str, dict] = _bundled_presets()

__all__ = [
    "DEFAULT_THEME",
    "PRESETS",
    "QApplication",
    "QColor",
    "QComboBox",
    "QDialog",
    "QFrame",
    "QHBoxLayout",
    "QLabel",
    "QLineEdit",
    "QListWidget",
    "QListWidgetItem",
    "QMessageBox",
    "QPixmap",
    "QPushButton",
    "QScrollArea",
    "QSlider",
    "QTabWidget",
    "QTimer",
    "QVBoxLayout",
    "QWidget",
    "Qt",
    "_ACCENT",
    "_ACCENT2",
    "_AlphaBar",
    "_BG",
    "_BORDER",
    "_ColorHistory",
    "_ContrastBadge",
    "_EyedropperOverlay",
    "_GROUPS",
    "_HueSatWheel",
    "_NON_COLOR_KEYS",
    "_PANEL",
    "_PANEL2",
    "_PreviewPane",
    "_SwatchLabel",
    "_TEXT",
    "_TEXT_DIM",
    "_build_dialog_ss",
    "_generate_palette",
    "_palette_to_theme",
    "_parse_color",
    "_to_css",
    "_wcag_autofix",
    "build_workspace_qss",
    "colorsys",
    "resolved_theme",
    "save_theme_to_resources",
    "translator",
]
