from __future__ import annotations

from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.features.utilities.text_cipher_engine.magic import DecodedChain, find_chains, step_name
from laitoxx.interfaces.gui.design_system import build_workspace_qss

_TRANSLATED_STEPS = ("char_codes", "morse", "braille", "caesar", "atbash", "reverse", "keyboard", "charset", "binary")


class CipherMagicDialog(QDialog):
    def __init__(self, source: str, theme: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translator.get("cipher_magic"))
        self.setObjectName("CipherMagicDialog")
        self.resize(860, 560)
        background = f"QDialog#CipherMagicDialog {{ background: {theme['surface_base_color']}; }}"
        self.setStyleSheet(build_workspace_qss(theme) + background)
        self.selected_text = ""
        message = ""
        try:
            self.chains = find_chains(source)
        except ValueError:
            self.chains = []
            message = translator.get("cipher_magic_too_long")
        layout = QVBoxLayout(self)
        note = QLabel(message or translator.get("cipher_magic_note" if self.chains else "cipher_magic_empty"))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.table = self._build_table()
        layout.addWidget(self.table, 1)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output, 1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.copy_button = QPushButton(translator.get("cipher_magic_copy"))
        self.copy_button.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.output.toPlainText()))
        self.use_button = QPushButton(translator.get("cipher_magic_use"))
        self.use_button.setProperty("variant", "primary")
        self.use_button.clicked.connect(self._use)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.use_button)
        layout.addLayout(buttons)
        self._show_selected()
        self.table.itemSelectionChanged.connect(self._show_selected)
        if self.chains:
            self.table.selectRow(0)

    def _build_table(self) -> QTableWidget:
        table = QTableWidget(len(self.chains), 3)
        table.setHorizontalHeaderLabels([translator.get(f"cipher_magic_{name}") for name in ("steps", "level", "result")])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        table.setColumnWidth(0, 290)
        table.setColumnWidth(1, 130)
        labels = {name: translator.get(f"cipher_step_{name}") for name in _TRANSLATED_STEPS}
        for row, chain in enumerate(self.chains):
            steps = " > ".join(step_name(step, labels) for step in chain.steps)
            values = (steps, translator.get(f"cipher_magic_{chain.level}"), " ".join(self._text(chain)[:200].split()))
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                table.setItem(row, column, item)
        return table

    @staticmethod
    def _text(chain: DecodedChain) -> str:
        return chain.text or translator.get("cipher_magic_file").format(kind=chain.file_type, size=chain.size)

    def _show_selected(self) -> None:
        row = self.table.currentRow()
        chain = self.chains[row] if 0 <= row < len(self.chains) else None
        self.output.setPlainText(self._text(chain) if chain else "")
        self.copy_button.setEnabled(chain is not None)
        self.use_button.setEnabled(bool(chain and chain.text))

    def _use(self) -> None:
        self.selected_text = self.output.toPlainText()
        self.accept()
