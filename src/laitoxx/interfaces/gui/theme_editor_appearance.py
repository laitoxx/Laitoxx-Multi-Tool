from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QFrame, QLabel, QPushButton

from .design_system import build_workspace_qss, resolved_theme
from .secondary_windows import polish_window
from .vector_icons import icon_color


class ThemeEditorAppearanceMixin:
    def _init_preview_timer(self):
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(90)
        self._preview_timer.timeout.connect(self._publish_preview)

    def _apply_editor_chrome(self):
        self.setStyleSheet(build_workspace_qss(self.theme_data))
        self._restyle_panels(self.theme_data)
        polish_window(self, self.theme_data, lambda _theme: self._apply_editor_chrome())
        theme = resolved_theme(self.theme_data)
        for index in range(self._list.count()):
            item = self._list.item(index)
            if not item.flags():
                item.setForeground(icon_color(theme["text_secondary_color"]))

    def _restyle_panels(self, theme):
        colors = resolved_theme(theme)
        for frame in self.findChildren(QFrame):
            if frame.frameShape() == QFrame.Shape.HLine:
                frame.setStyleSheet(f"background: {colors['border_subtle_color']}; border: none; max-height: 1px;")
        for pane, role in ((self._left_pane, "sidebar"), (self._center_pane, "editor"), (self._right_pane, "sidebar")):
            pane.setStyleSheet("")
            pane.setProperty("panelRole", role)
        for tabs in (self._center_tabs, self._right_tabs):
            tabs.setStyleSheet("")
        for label in self.findChildren(QLabel):
            if label is self._swatch or self._preview_pane.isAncestorOf(label):
                continue
            if label.styleSheet():
                label.setStyleSheet("")
                if not label.objectName():
                    label.setObjectName("Muted")
        for button in self.findChildren(QPushButton):
            if self._preview_pane.isAncestorOf(button):
                continue
            button.setStyleSheet("")
        self._btn_apply.setProperty("variant", "primary")

    def _publish_preview(self):
        self._apply_editor_chrome()
        self._set_parent_preview(self.theme_data)

    def _set_parent_preview(self, data):
        parent = self.parent()
        if parent is not None and hasattr(parent, "theme_data") and hasattr(parent, "apply_theme"):
            parent.theme_data = dict(data)
            parent.apply_theme()
        elif parent is not None and hasattr(parent, "_theme_data") and hasattr(parent, "_apply_theme"):
            parent._theme_data = dict(data)
            parent._apply_theme()

    def reject(self):
        self._preview_timer.stop()
        self._set_parent_preview(self.original_theme)
        super().reject()

    def accept(self):
        self._preview_timer.stop()
        self._set_parent_preview(self.theme_data)
        super().accept()

    def closeEvent(self, event):
        self._preview_timer.stop()
        self._set_parent_preview(self.original_theme)
        super().closeEvent(event)
