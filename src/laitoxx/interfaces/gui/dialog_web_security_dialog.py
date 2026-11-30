from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from laitoxx.core.localization.i18n import translator

from .dialog_helpers import build_ok_cancel_buttons as _build_ok_cancel_buttons


class WebSecurityDialog(QDialog):
    _CHECKS = [
        ("ws_check_ssl", "ssl"),
        ("ws_check_cors", "cors"),
        ("ws_check_redirect", "redirect"),
        ("ws_check_headers", "headers"),
        ("ws_check_all", "all"),
    ]

    def __init__(self, parent=None, tool_name="Web Security Tools"):
        super().__init__(parent)
        self.setWindowTitle(translator.get("Web Security Tools"))
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)

        info = QLabel(translator.get("ws_dialog_hint"))
        info.setWordWrap(True)
        layout.addWidget(info)

        form = QFormLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(translator.get("ws_target").rstrip(":"))
        form.addRow(translator.get("ws_target"), self.url_input)

        self.check_combo = QComboBox()
        for label, value in self._CHECKS:
            self.check_combo.addItem(translator.get(label), value)
        form.addRow(translator.get("ws_check"), self.check_combo)
        layout.addLayout(form)

        layout.addWidget(_build_ok_cancel_buttons(self))

    def get_values(self):
        url = self.url_input.text().strip()
        if not url:
            return None
        return {"url": url, "check": self.check_combo.currentData()}
