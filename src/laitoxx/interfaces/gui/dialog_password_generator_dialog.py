from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
)

from laitoxx.core.localization.i18n import translator

from .dialog_helpers import build_ok_cancel_buttons as _build_ok_cancel_buttons


class PasswordGeneratorDialog(QDialog):
    def __init__(self, parent=None, tool_name="Password Generator"):
        super().__init__(parent)
        self.setWindowTitle("Password Generator")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)

        form = QFormLayout()

        self.length_input = QLineEdit("16")
        form.addRow(translator.get("pg_length_label"), self.length_input)

        self.count_input = QLineEdit("1")
        form.addRow(translator.get("pg_count_label"), self.count_input)

        self.custom_input = QLineEdit()
        self.custom_input.setPlaceholderText(translator.get("pg_custom_hint"))
        self.custom_input.textChanged.connect(self._toggle_presets)
        form.addRow(translator.get("pg_use_only_chars"), self.custom_input)

        self.exclude_input = QLineEdit()
        self.exclude_input.setPlaceholderText(translator.get("pg_exclude_hint"))
        form.addRow(translator.get("pg_exclude_label"), self.exclude_input)

        self._preset_widgets = []
        self.cb_upper = QCheckBox(translator.get("pg_upper"))
        self.cb_lower = QCheckBox(translator.get("pg_lower"))
        self.cb_digits = QCheckBox(translator.get("pg_digits"))
        self.cb_symbols = QCheckBox(translator.get("pg_symbols"))
        for cb in (self.cb_upper, self.cb_lower, self.cb_digits, self.cb_symbols):
            cb.setChecked(True)
            self._preset_widgets.append(cb)
            form.addRow("", cb)

        layout.addLayout(form)

        layout.addWidget(_build_ok_cancel_buttons(self))

    def _toggle_presets(self, text):
        for w in self._preset_widgets:
            w.setEnabled(not bool(text.strip()))

    def get_values(self):
        try:
            length = int(self.length_input.text())
            count = int(self.count_input.text())
        except ValueError:
            return None
        return {
            "length": length,
            "count": count,
            "custom_chars": self.custom_input.text().strip(),
            "exclude_chars": self.exclude_input.text().strip(),
            "use_upper": self.cb_upper.isChecked(),
            "use_lower": self.cb_lower.isChecked(),
            "use_digits": self.cb_digits.isChecked(),
            "use_symbols": self.cb_symbols.isChecked(),
        }
