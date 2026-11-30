# ruff: noqa: F405

from .theme_editor_appearance import ThemeEditorAppearanceMixin
from .theme_editor_context import *  # noqa: F403
from .theme_editor_part1 import ThemeEditorDialogMixin1
from .theme_editor_part2 import ThemeEditorDialogMixin2
from .theme_editor_part3 import ThemeEditorDialogMixin3
from .theme_editor_part4 import ThemeEditorDialogMixin4


class ThemeEditorDialog(
    ThemeEditorAppearanceMixin,
    ThemeEditorDialogMixin1,
    ThemeEditorDialogMixin2,
    ThemeEditorDialogMixin3,
    ThemeEditorDialogMixin4,
    QDialog,
):
    def __init__(self, parent, current_theme: dict):
        super().__init__(parent)
        self.setWindowTitle(translator.get("theme_editor_title"))
        self.setMinimumSize(960, 600)
        self.resize(1220, 820)

        self.theme_data = current_theme.copy()
        self.original_theme = current_theme.copy()
        self._current_key: str | None = None
        self._updating_hex = False
        self._last_palette: list[QColor] = []
        self._colorblind_mode: str = "none"
        self._preview_dark: bool = True
        self._eyedropper: _EyedropperOverlay | None = None


        catalogs = translator.translations
        english_map = catalogs.get("en", {}).get("theme_map", {})
        local_map = catalogs.get(translator.lang, {}).get("theme_map", {})
        self._theme_map: dict[str, str] = dict(english_map) if isinstance(english_map, dict) else {}
        if isinstance(local_map, dict):
            self._theme_map.update(local_map)

        self._init_preview_timer()
        self._build_ui()
        self._apply_editor_chrome()
        self._populate_list()
        self._populate_library()
        for index in range(self._list.count()):
            if self._list.item(index).data(Qt.ItemDataRole.UserRole):
                self._list.setCurrentRow(index)
                break
        self._apply_editor_chrome()
        self._update_preview()
