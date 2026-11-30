from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication, QWidget
from runtime_window_lifecycle_audit import events

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.theme import load_theme, normalize_theme, save_theme
from laitoxx.core.settings.theme_palette import contrast
from laitoxx.features.osint.google_osint_dialog import GoogleOsintDialog
from laitoxx.interfaces.gui import network_info_window as network_module
from laitoxx.interfaces.gui.design_system import resolved_theme
from laitoxx.interfaces.gui.image_search_window import ImageSearchWindow
from laitoxx.interfaces.gui.theme_editor import ThemeEditorDialog
from laitoxx.interfaces.gui.tongue_window import TongueWindow

ROOT = Path(__file__).resolve().parents[1]


def migration():
    legacy = dict(text_area_bg_color="#fafafa", text_area_text_color="#172632", title_text_color="#146f73")
    data = normalize_theme(legacy)
    assert data["window_bg_color"] == "#fafafa" and data["accent_color"] == "#146f73"
    assert normalize_theme(data) == data
    custom = dict(data, custom_note="preserve", surface_base_color="#ffffff", semantic_text_primary_color="#123456")
    assert resolved_theme(custom)["text_primary_color"] == "#123456"
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "theme.json"
        save_theme(str(path), custom)
        assert load_theme(str(path)) == custom
        path.write_text("[]")
        assert load_theme(str(path)) is None
        path.write_text("{")
        assert load_theme(str(path)) is None
    previous = translator.language
    for language in ("en", "ru", "uk", "tr"):
        translator.language = language
        assert "{count}" in translator.get("is_search_done")
        assert "3" in translator.get("is_search_done", count=3)
    translator.language = previous


def palettes():
    host = QWidget()
    host.theme_data = {}
    with patch.object(network_module, "QWebEngineView", None):
        windows = [GoogleOsintDialog(host), ImageSearchWindow(host), network_module.NetworkInfoWindow(host), TongueWindow(host)]
    shots = Path(tempfile.mkdtemp(prefix="ltx-theme-previews-"))
    for path in sorted((ROOT / "resources/themes").glob("*.json")):
        data = load_theme(str(path))
        assert data is not None and data["schema_version"] == 2
        assert data == normalize_theme(data)
        theme = resolved_theme(data)
        assert theme["text_primary_color"] == data["text_area_text_color"]
        assert theme["text_secondary_color"] == data["text_secondary_color"]
        for key in ("text_primary_color", "text_secondary_color"):
            for surface in ("surface_base_color", "surface_raised_color", "surface_input_color"):
                assert contrast(theme[key], theme[surface]) >= 4.5, (path.name, key, surface)
        for window in windows:
            window.update_theme(data)
            assert data["accent_color"] in window.styleSheet()
            window.show()
            events()
            assert not window.grab().isNull()
            if path.stem in {"dracula", "classic_light"}:
                window.grab().save(str(shots / f"{path.stem}-{type(window).__name__}.png"))
            window.hide()
        if path.stem in {"dracula", "classic_light"}:
            editor = ThemeEditorDialog(host, data)
            assert editor.get_theme_data() == data
            assert not any(editor._list.item(i).data(256) == "schema_version" for i in range(editor._list.count()))
            editor.show()
            events()
            editor.grab().save(str(shots / f"{path.stem}-editor.png"))
            editor.reject()
            editor.deleteLater()
        print(f"PASS palette {path.stem}")
    for window in windows:
        window.close()
        window.deleteLater()
    host.deleteLater()
    events()
    print(f"PREVIEWS {shots}")


def main():
    app = QApplication(["theme-compat-audit"])
    app.setQuitOnLastWindowClosed(False)
    migration()
    palettes()
    print("PASS legacy migration, explicit overrides, 14 palettes and image translations")


if __name__ == "__main__":
    main()
