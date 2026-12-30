from __future__ import annotations

import itertools
import json

import pytest

from laitoxx.core.settings.paths import BUNDLED_THEMES_DIR
from laitoxx.core.settings.theme import DEFAULT_THEME, load_theme
from laitoxx.core.settings.theme_palette import contrast, rgb

NAMES = sorted(path.stem for path in BUNDLED_THEMES_DIR.glob("*.json"))
SURFACES = ("window_bg_color", "panel_bg_color", "sidebar_bg_color", "text_area_bg_color", "button_bg_color", "button_hover_bg_color")
TEXTS = ("text_area_text_color", "text_secondary_color")
SIGNALS = ("accent_color", "danger_color", "warning_color", "success_color")


def _theme(name):
    return load_theme(str(BUNDLED_THEMES_DIR / f"{name}.json"))


def _distance(first, second):
    return sum((left - right) ** 2 for left, right in zip(rgb(first), rgb(second), strict=True)) ** 0.5


@pytest.mark.parametrize("name", NAMES)
def test_text_is_readable(name):
    theme = _theme(name)
    for text, surface in itertools.product(TEXTS, SURFACES):
        assert contrast(theme[text], theme[surface]) >= 4.5, (text, surface)
    for signal, surface in itertools.product(SIGNALS, SURFACES[:4]):
        assert contrast(theme[signal], theme[surface]) >= 4.5, (signal, surface)


@pytest.mark.parametrize("name", NAMES)
def test_graph_labels_are_readable(name):
    theme = _theme(name)
    for key, color in theme.items():
        if key.startswith("graph_node_") and key not in {"graph_node_text_color", "graph_node_border_color"}:
            assert contrast(theme["graph_node_text_color"], color) >= 4.5, key


@pytest.mark.parametrize("name", NAMES)
def test_every_theme_is_complete(name):
    data = json.loads((BUNDLED_THEMES_DIR / f"{name}.json").read_text(encoding="utf-8"))
    assert set(DEFAULT_THEME) <= set(data) and data["schema_version"] == 2


def test_themes_differ_from_each_other():
    for first, second in itertools.combinations(NAMES, 2):
        left, right = _theme(first), _theme(second)
        colors = sum(_distance(left[key], right[key]) for key in ("accent_color", "window_bg_color", "panel_bg_color"))
        assert colors >= 60, (first, second)


def test_the_built_in_default_matches_its_file():
    assert {**DEFAULT_THEME, "schema_version": 2} == _theme("default")


def _application():
    widgets = pytest.importorskip("PyQt6.QtWidgets")
    return widgets.QApplication.instance() or widgets.QApplication([])


def test_editor_presets_match_the_bundled_themes():
    app = _application()
    from laitoxx.interfaces.gui.theme_editor import ThemeEditorDialog
    from laitoxx.interfaces.gui.theme_editor_context import PRESETS

    assert app is not None and len(PRESETS) == len(NAMES)
    dialog = ThemeEditorDialog(None, _theme("white"))
    dialog._apply_preset("Nord")
    assert dialog.theme_data["accent_color"] == _theme("nord")["accent_color"]


@pytest.mark.parametrize("name", ["white", "cyberpunk"])
def test_graph_dialogs_take_the_colors_of_their_window(name):
    app = _application()
    from PyQt6.QtWidgets import QWidget

    from laitoxx.interfaces.gui.graph_dialog_theme import _TOKENS
    from laitoxx.interfaces.gui.graph_node_dialog import NodeDialog

    window = QWidget()
    window.theme_data = _theme(name)
    dialog = NodeDialog(window)
    styles = "".join(item.styleSheet() for item in [dialog, *dialog.findChildren(QWidget)] if item.property("_color") is None)
    assert app is not None and window.theme_data["accent_color"] in styles
    assert not [fixed for fixed in _TOKENS if fixed.startswith("#") and fixed in styles]
