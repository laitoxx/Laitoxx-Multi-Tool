from __future__ import annotations

import os

from .paths import (
    DATA_DIR,
    DEFAULT_BG_FILE,
    DEFAULT_THEME_FILE,
    PROJECT_ROOT,
)
from .visual_effects import DEFAULT_EFFECTS

_PROJECT_ROOT = str(PROJECT_ROOT)


def _to_relative(path: str) -> str:

    if not os.path.isabs(path):
        return path
    try:
        return os.path.relpath(path, _PROJECT_ROOT)
    except ValueError:

        return path


def _to_absolute(path: str) -> str:

    if os.path.isabs(path):
        return path
    return os.path.normpath(os.path.join(_PROJECT_ROOT, path))


def _is_allowed_asset_path(path: str) -> bool:

    abs_path = _to_absolute(path)
    for root in (_PROJECT_ROOT, str(DATA_DIR)):
        try:
            if not os.path.relpath(abs_path, root).startswith(".."):
                return True
        except ValueError:
            continue
    return False


_DEFAULTS: dict = {
    "open_website_on_startup": True,
    "performance_mode": False,
    "visual_effects": DEFAULT_EFFECTS.copy(),
    "language": "en",
    "theme_path": _to_relative(DEFAULT_THEME_FILE),
    "background_path": _to_relative(DEFAULT_BG_FILE),
    "proxy": {
        "enabled": False,
        "type": "http",
        "host": "",
        "port": "",
        "username": "",
        "password": "",
        "routing": {"bypass_defaults": True, "plugins": {"mode": "inherit"}},
    },
    "favorite_themes": [],
    "auto_theme_schedule": False,
    "day_theme": "",
    "night_theme": "",
    "day_start": 8,
    "night_start": 20,
    "advanced_web_scanner": {},
    "tongue": {},
    "integrations": {},
    "style_mode": "glass",
    "font_family": "Segoe UI",
    "code_font_family": "Cascadia Mono",
    "font_size": 13,
}
