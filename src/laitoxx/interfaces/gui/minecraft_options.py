from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.minecraft import MODULES, MinecraftOptions
from laitoxx.interfaces.gui.design_system import build_workspace_qss
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton


def _t(key: str, **kwargs) -> str:
    return translator.get(key, **kwargs)


def _lines(widget: QPlainTextEdit) -> list[str]:
    return [line.strip() for line in widget.toPlainText().splitlines() if line.strip()]


class MinecraftOptionsDialog(QDialog):
    def __init__(self, options: MinecraftOptions, parent=None, theme_data: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle(_t("mc_options"))
        self.setMinimumWidth(560)
        self.setStyleSheet(build_workspace_qss(theme_data or {}))
        root = QVBoxLayout(self)
        modules = QGroupBox(_t("mc_modules"))
        grid = QGridLayout(modules)
        self.checks: dict[str, QCheckBox] = {}
        for index, name in enumerate(MODULES):
            check = QCheckBox(_t(f"mc_module_{name}"))
            check.setChecked(name in options.modules)
            check.setEnabled(name != "identity")
            self.checks[name] = check
            grid.addWidget(check, index // 3, index % 3)
        root.addWidget(modules)
        enrich = QHBoxLayout()
        enrich.addWidget(QLabel(_t("mc_enrich_limit")))
        self.enrich = QSpinBox()
        self.enrich.setRange(0, 100)
        self.enrich.setValue(options.enrich_servers)
        enrich.addWidget(self.enrich)
        enrich.addStretch()
        root.addLayout(enrich)
        discord = QGroupBox(_t("mc_discordsrv"))
        discord_layout = QVBoxLayout(discord)
        hint = QLabel(_t("mc_discordsrv_hint"))
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        discord_layout.addWidget(hint)
        self.linked = QListWidget()
        self.linked.addItems(options.linked_accounts)
        self.linked.setMaximumHeight(90)
        discord_layout.addWidget(self.linked)
        row = QHBoxLayout()
        add = QPushButton(_t("mc_add_file"))
        add.clicked.connect(self._add_file)
        remove = QPushButton(_t("mc_remove"))
        remove.clicked.connect(lambda: [self.linked.takeItem(self.linked.row(item)) for item in self.linked.selectedItems()])
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        discord_layout.addLayout(row)
        root.addWidget(discord)
        self.panels = self._text_box(root, _t("mc_litebans"), _t("mc_litebans_hint"), options.litebans_panels)
        self.stores = self._text_box(root, _t("mc_stores"), _t("mc_stores_hint"), options.extra_stores)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _text_box(self, root, title: str, hint: str, values: list[str]) -> QPlainTextEdit:
        group = QGroupBox(title)
        layout = QVBoxLayout(group)
        label = QLabel(hint)
        label.setWordWrap(True)
        label.setObjectName("Muted")
        layout.addWidget(label)
        editor = QPlainTextEdit("\n".join(values))
        editor.setMaximumHeight(70)
        layout.addWidget(editor)
        root.addWidget(group)
        return editor

    def _add_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, _t("mc_discordsrv"), "", "JSON (*.json)")
        if path:
            self.linked.addItem(path)

    def options(self) -> MinecraftOptions:
        return MinecraftOptions(
            modules=tuple(name for name, check in self.checks.items() if check.isChecked()),
            linked_accounts=[self.linked.item(index).text() for index in range(self.linked.count())],
            extra_stores=[url for url in _lines(self.stores) if url.startswith(("http://", "https://"))],
            litebans_panels=[url for url in _lines(self.panels) if url.startswith(("http://", "https://")) and "{username}" in url],
            enrich_servers=self.enrich.value(),
        )
