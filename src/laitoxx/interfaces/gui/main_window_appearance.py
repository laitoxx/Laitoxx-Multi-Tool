import logging
import os

from PyQt6 import sip
from PyQt6.QtGui import QResizeEvent
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QLabel,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.app_settings import settings
from laitoxx.core.settings.background import default_background, import_background
from laitoxx.core.settings.paths import DEFAULT_THEME_FILE
from laitoxx.core.settings.theme import (
    load_default_theme,
    load_theme,
    save_theme_to_resources,
)
from laitoxx.interfaces.gui.design_system import build_workspace_qss, resolved_theme
from laitoxx.interfaces.gui.theme_editor import ThemeEditorDialog

from .motion import refresh_visuals
from .power_saving import apply_power_saving
from .theme_qt_palette import theme_palette
from .vector_icons import icon


class MainWindowAppearanceMixin:
    def _apply_performance_mode(self):

        apply_power_saving()

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self.background_container.setGeometry(self.rect())
        self.ui_container.setGeometry(self.rect())
        self.ui_container.raise_()

    def _set_background(self, path):
        if not path or not os.path.exists(path):
            path = default_background()
        if not path or not os.path.exists(path):
            self._set_output("Background file not found.")
            return
        try:
            bg_dir = os.path.abspath(os.path.dirname(default_background()))
            if not os.path.abspath(path).startswith(bg_dir):
                path = import_background(path)
        except OSError:
            pass
        if not self.background_container.set_source(path):
            self._set_output(f"Cannot load background: {path}")
            return
        settings.background_path = path

    def _load_and_set_initial_background(self):
        path = settings.background_path or default_background()
        self._set_background(path)


    def load_initial_theme(self, use_last_saved=True):
        self.theme_data = load_default_theme()
        if use_last_saved:
            theme_path = settings.theme_path
            if theme_path:
                saved = load_theme(theme_path)
                if saved:
                    self.theme_data = saved
                else:
                    settings.theme_path = DEFAULT_THEME_FILE
        self._inject_appearance_settings()

    def _inject_appearance_settings(self):

        self.theme_data["style_mode"] = settings.style_mode
        self.theme_data["font_family"] = settings.font_family
        self.theme_data["code_font_family"] = settings.code_font_family
        self.theme_data["font_size"] = settings.font_size

    def apply_theme(self):
        self._inject_appearance_settings()
        td = resolved_theme(self.theme_data)
        _br = td.get("border_radius", 10)
        workspace_qss = build_workspace_qss(td)
        self.setStyleSheet(workspace_qss)
        self.main_container.setStyleSheet(
            f"QWidget#WorkspaceRoot {{ background: {td['surface_base_color']}; }}" if settings.performance_mode else ""
        )
        self.brand_icon.set_icon(color=td["accent_color"])
        self.activity_icon.set_icon(color=td["success_color"])
        self.search_icon_action.setIcon(icon("search", td["text_secondary_color"]))
        for window in QApplication.topLevelWidgets():
            refresh_visuals(window, td)
        if self.unhide_button:
            self.unhide_button.setStyleSheet(workspace_qss)
        scrollbar = (
            "QScrollBar:vertical { border: none; background: transparent; width: 8px;"
            " margin: 0; border-radius: 4px; }"
            "QScrollBar::handle:vertical { background-color: PLACEHOLDER_scrollbar_handle_color;"
            " min-height: 24px; border-radius: 4px; }"
            "QScrollBar::handle:vertical:hover { background-color: PLACEHOLDER_scrollbar_handle_hover_color; }"
            "QScrollBar::handle:vertical:pressed { background-color: PLACEHOLDER_accent_color; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }"
            "QScrollBar:horizontal { border: none; background: transparent; height: 8px;"
            " margin: 0; border-radius: 4px; }"
            "QScrollBar::handle:horizontal { background-color: PLACEHOLDER_scrollbar_handle_color;"
            " min-width: 24px; border-radius: 4px; }"
            "QScrollBar::handle:horizontal:hover { background-color: PLACEHOLDER_scrollbar_handle_hover_color; }"
            "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }"
            "QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }"
        )
        for key in ("scrollbar_handle_color", "scrollbar_handle_hover_color", "accent_color"):
            scrollbar = scrollbar.replace(f"PLACEHOLDER_{key}", td[key])
        text_area = (
            f"QPlainTextEdit {{ background-color: {td['text_area_bg_color']};"
            f" border: 1px solid {td['text_area_border_color']};"
            f" border-radius: {_br}px; color: {td['text_area_text_color']}; font-size: 14px; }}"
        )
        self.output_area.setStyleSheet(text_area + scrollbar)
        tooltip_style = (
            f"QToolTip {{ color: {td.get('text_area_text_color', 'white')}; "
            f"background-color: {td.get('text_area_bg_color', 'rgba(20,20,20,255)')}; "
            f"border: 1px solid {td.get('text_area_border_color', 'gray')}; }}"
        )

        QApplication.setPalette(theme_palette(td))
        QApplication.instance().setStyleSheet(workspace_qss + scrollbar + tooltip_style)

        for attr in (
            "_terminal_window", "_graph_editor_window", "_username_osint_window",
            "_image_search_window", "_google_osint_window", "_web_crawler_window",
            "_advanced_web_scanner_window",
            "_network_info_ip_window",
            "_network_info_mac_window",
            "_network_info_website_window",
            "_leak_person_window",
            "_steganography_window",
            "_tongue_window",
            "_contact_phone_window",
            "_contact_email_window",
            "_cognipass_window",
            "_masscan_window",
            "_site_passport_window",
            "_email_message_window",
            "_telegram_window",
        ):
            window = getattr(self, attr, None)
            if window is not None and not sip.isdeleted(window) and hasattr(window, "update_theme"):
                window.update_theme(td)
        for label in self.findChildren(QLabel):
            try:
                if label.property("is_title"):
                    label.setStyleSheet(f"color: {td['title_text_color']}; padding-top: 10px; background: transparent;")
            except RuntimeError:

                continue
        self.stacked_widget.setStyleSheet("QStackedWidget { background: transparent; }")
        for i in range(self.stacked_widget.count()):
            self.stacked_widget.widget(i).setStyleSheet("QWidget#ToolMenu { background: transparent; }")

    def _load_theme_from_file(self):
        filepath, _ = QFileDialog.getOpenFileName(self, translator.get("change_theme"), "", "JSON Files (*.json)")
        if filepath:
            new_theme = load_theme(filepath)
            if new_theme:
                self.theme_data = new_theme
                self.apply_theme()
                name = os.path.splitext(os.path.basename(filepath))[0]
                saved_path = save_theme_to_resources(name, self.theme_data)
                settings.theme_path = saved_path
            else:
                self._set_output(translator.get("load_theme_error"))

    def _check_theme_schedule(self):
        if not settings.auto_theme_schedule:
            return
        import datetime

        hour = datetime.datetime.now().hour
        if hour == self._last_schedule_hour:
            return
        target = None
        if settings.day_theme and hour == settings.day_start:
            target = settings.day_theme
        elif settings.night_theme and hour == settings.night_start:
            target = settings.night_theme
        if target:
            from laitoxx.core.settings.theme import load_theme

            data = load_theme(target)
            if data:
                self.theme_data = data
                settings.theme_path = target
                self.apply_theme()
                self._last_schedule_hour = hour

    def _create_new_theme(self):
        editor = ThemeEditorDialog(self, self.theme_data)
        if editor.exec():
            self.theme_data = editor.get_theme_data()
            name, ok = QInputDialog.getText(
                self,
                translator.get("theme_name_title"),
                translator.get("theme_name_prompt"),
            )
            if ok and name:
                saved_path = save_theme_to_resources(name, self.theme_data)
                settings.theme_path = saved_path
                logging.info(translator.get("theme_saved_success", path=saved_path))
        self.apply_theme()
