from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette

from laitoxx.core.settings.theme_palette import rgb

_ROLES = {
    "Window": "surface_base_color",
    "WindowText": "text_primary_color",
    "Base": "surface_input_color",
    "AlternateBase": "surface_raised_color",
    "Text": "text_primary_color",
    "PlaceholderText": "text_muted_color",
    "Button": "surface_raised_color",
    "ButtonText": "text_primary_color",
    "Mid": "border_strong_color",
    "Dark": "border_strong_color",
    "Highlight": "accent_color",
    "HighlightedText": "accent_text_color",
    "Accent": "accent_color",
    "Link": "accent_color",
}


def theme_palette(theme: dict) -> QPalette:
    # I color the parts that no stylesheet covers, otherwise they follow the light or dark mode of the system.
    palette = QPalette()
    for role, token in _ROLES.items():
        palette.setColor(QPalette.ColorRole[role], QColor(*rgb(theme[token])))
    return palette
