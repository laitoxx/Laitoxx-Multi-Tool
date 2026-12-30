from __future__ import annotations

from PyQt6.QtWidgets import QWidget

from .graph_ui_style import (
    _ACCENT,
    _ACCENT2,
    _ACCENT_DIM,
    _BG_DEEP,
    _BORDER,
    _BORDER_FOCUS,
    _TEXT_DIM,
    _TEXT_PRI,
    _TEXT_SEC,
)
from .theme_resolution import resolved_theme

# I map every fixed color of the graph dialogs to the token that plays the same role in a theme.
_TOKENS = {
    _BG_DEEP: "surface_base_color",
    _TEXT_PRI: "text_primary_color",
    _TEXT_SEC: "text_secondary_color",
    _TEXT_DIM: "text_muted_color",
    _BORDER: "border_subtle_color",
    _BORDER_FOCUS: "accent_color",
    _ACCENT_DIM: "accent_color",
    _ACCENT2: "accent_color",
    _ACCENT: "accent_color",
    "rgba(255,255,255,0.03)": "surface_input_color",
    "rgba(255,255,255,0.04)": "surface_input_color",
    "rgba(255,255,255,0.06)": "surface_hover_color",
    "rgba(255,255,255,0.07)": "border_subtle_color",
    "rgba(192,132,252,0.06)": "surface_raised_color",
    "rgba(0,0,0,0.5)": "surface_input_color",
    "#c4b5fd": "text_primary_color",
    "color: white": "accent_text_color",
}


def owner_theme(widget: QWidget | None) -> dict:
    # I take the colors from the nearest window that knows them.
    while widget is not None:
        for name in ("_theme", "theme_data"):
            theme = getattr(widget, name, None)
            if isinstance(theme, dict) and theme:
                return theme
        widget = widget.parentWidget()
    return {}


def theme_dialog(dialog: QWidget) -> None:
    theme = resolved_theme(owner_theme(dialog.parentWidget()))
    for widget in [dialog, *dialog.findChildren(QWidget)]:
        css = widget.styleSheet()
        # I leave the color swatches alone, because they show the colors of the node itself.
        if not css or widget.property("_color") is not None:
            continue
        for fixed, token in _TOKENS.items():
            css = css.replace(fixed, f"color: {theme[token]}" if fixed.startswith("color:") else theme[token])
        widget.setStyleSheet(css)
