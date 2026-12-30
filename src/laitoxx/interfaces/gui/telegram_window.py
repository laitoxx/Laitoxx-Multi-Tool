from __future__ import annotations

from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.telegram.errors import TelegramError
from laitoxx.features.osint.telegram.service import TelegramWorker
from laitoxx.interfaces.gui.design_system import build_workspace_qss
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.secondary_windows import WindowHeader, polish_window
from laitoxx.interfaces.gui.telegram_account_dialog import TelegramAccountDialog
from laitoxx.interfaces.gui.telegram_common import JobOwner, error_text, tr
from laitoxx.interfaces.gui.telegram_research_page import TelegramResearchPage


class TelegramWindow(JobOwner, QDialog):
    def __init__(self, parent=None, theme_data: dict | None = None, worker: TelegramWorker | None = None):
        super().__init__(parent)
        self.theme_data, self.worker = dict(theme_data or {}), worker or TelegramWorker()
        self.setWindowTitle(translator.get("Telegram Worker"))
        self.setMinimumSize(900, 620)
        self.resize(1160, 800)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)
        root.addWidget(WindowHeader(translator.get("Telegram Worker"), translator.get("tool_desc_telegram"), "send"))
        self.stack = QStackedWidget()
        self.stack.addWidget(self._vault_page())
        self.research = TelegramResearchPage(self.worker)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._accounts_page(), tr("accounts"))
        self.tabs.addTab(self.research, tr("research"))
        self.stack.addWidget(self.tabs)
        root.addWidget(self.stack, 1)
        self._show_vault()
        self.update_theme(self.theme_data)

    def _vault_page(self) -> QWidget:
        page, column = QWidget(), QWidget()
        outer, layout = QVBoxLayout(page), QVBoxLayout(column)
        column.setFixedWidth(560)
        outer.addStretch(1)
        # I center with stretches, because an alignment makes Qt ignore the height of wrapped text.
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(column)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)
        self.vault_note = QLabel()
        self.vault_note.setWordWrap(True)
        self.password, self.repeat = QLineEdit(), QLineEdit()
        for field, hint in ((self.password, "password"), (self.repeat, "password_repeat")):
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setPlaceholderText(tr(hint))
            field.setMinimumHeight(38)
            field.returnPressed.connect(self.open_vault)
        self.vault_status = QLabel()
        self.vault_status.setWordWrap(True)
        self.open_button = QPushButton()
        self.open_button.setProperty("variant", "primary")
        self.open_button.setMinimumHeight(38)
        self.open_button.clicked.connect(self.open_vault)
        self.reset_button = QPushButton(tr("reset"))
        self.reset_button.clicked.connect(self.reset_vault)
        for widget in (self.vault_note, self.password, self.repeat, self.vault_status, self.open_button, self.reset_button):
            layout.addWidget(widget)
        return page

    def _accounts_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([tr("name"), tr("username"), tr("phone"), "ID", "DC", tr("device_model")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        layout.addWidget(self.table, 1)
        note = QLabel(tr("accounts_note"))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        for name, action in (("login", lambda: self.add_account(False)), ("import", lambda: self.add_account(True)),
                             ("remove", self.remove_account), ("lock", self.lock)):
            button = QPushButton(tr(name))
            button.setMinimumHeight(38)
            button.clicked.connect(lambda _checked=False, run=action: run())
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        return page

    def update_theme(self, theme_data: dict) -> None:
        self.theme_data = dict(theme_data or {})
        self.setStyleSheet(build_workspace_qss(self.theme_data))
        polish_window(self, self.theme_data)
        self.research.view.set_theme(self.theme_data)

    def _show_vault(self, message: str = "") -> None:
        exists = self.worker.vault.exists
        self.password.clear()
        self.repeat.clear()
        self.repeat.setVisible(not exists)
        self.reset_button.setVisible(exists)
        self.vault_note.setText(tr("vault_unlock" if exists else "vault_create"))
        self.open_button.setText(tr("unlock" if exists else "create"))
        self.vault_status.setText(message)
        self._vault_busy(False)
        self.stack.setCurrentIndex(0)
        self.password.setFocus()

    def _vault_busy(self, busy: bool) -> None:
        for widget in (self.password, self.repeat, self.open_button, self.reset_button):
            widget.setEnabled(not busy)

    def open_vault(self) -> None:
        password, vault = self.password.text(), self.worker.vault
        if self.job is not None or not password:
            return
        if not vault.exists and password != self.repeat.text():
            self.vault_status.setText(tr("password_differs"))
            return
        self._vault_busy(True)
        self.start_job(lambda: vault.unlock(password) if vault.exists else vault.create(password),
                       lambda _result: self._opened(), lambda error: self._show_vault(error_text(error)))

    def _opened(self) -> None:
        self.password.clear()
        self.repeat.clear()
        self._show_accounts()
        self.tabs.setCurrentIndex(1 if self.table.rowCount() else 0)
        self.stack.setCurrentIndex(1)

    def reset_vault(self) -> None:
        if self._confirmed("reset_confirm"):
            self.worker.vault.delete()
            self._show_vault()

    def _confirmed(self, key: str, **values) -> bool:
        answer = QMessageBox.question(self, translator.get("Telegram Worker"), tr(key, **values),
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        return answer == QMessageBox.StandardButton.Yes

    def _show_accounts(self) -> None:
        accounts = self.worker.vault.accounts()
        self.table.setRowCount(len(accounts))
        for row, item in enumerate(accounts):
            values = (item["name"], item["username"] and f"@{item['username']}", item["phone"], item["id"], str(item["dc"]),
                      item["device"]["device_model"])
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.research.show_accounts(accounts)

    def add_account(self, importing: bool) -> None:
        if self.research.job is not None:
            return
        if TelegramAccountDialog(self.worker, importing, self.theme_data, self).exec():
            self._show_accounts()

    def remove_account(self) -> None:
        row = self.table.currentRow()
        if row < 0 or self.research.job is not None:
            return
        name, identifier = self.table.item(row, 0).text(), self.table.item(row, 3).text()
        if self._confirmed("remove_confirm", name=name):
            try:
                self.worker.remove(identifier)
            except (TelegramError, OSError) as error:
                QMessageBox.warning(self, translator.get("Telegram Worker"), error_text(error))
            self._show_accounts()

    def lock(self) -> None:
        self.research.stop()
        self.worker.lock()
        self._show_vault()

    def closeEvent(self, event) -> None:
        self.stop_job()
        self.research.stop()
        self.worker.close()
        super().closeEvent(event)
