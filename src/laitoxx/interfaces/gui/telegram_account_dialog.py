from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from laitoxx.features.osint.telegram.client import Credentials, Device, default_device
from laitoxx.features.osint.telegram.errors import TelegramError
from laitoxx.features.osint.telegram.service import TelegramWorker
from laitoxx.interfaces.gui.design_system import build_workspace_qss
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.secondary_windows import polish_window
from laitoxx.interfaces.gui.telegram_common import JobOwner, error_text, tr

_DEVICE = ("device_model", "system_version", "app_version", "lang_code", "system_lang_code")


class TelegramAccountDialog(JobOwner, QDialog):
    def __init__(self, worker: TelegramWorker, importing: bool, theme_data: dict, parent=None):
        super().__init__(parent)
        self.worker, self.importing, self.account = worker, importing, None
        self.setWindowTitle(tr("import" if importing else "login"))
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._details())
        self.code = self._step("code", False)
        self.password = self._step("cloud_password", True)
        layout.addWidget(self.stack)
        self.status = QLabel(tr("import_note" if importing else "login_note"))
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        self.status.setOpenExternalLinks(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton(tr("cancel"))
        cancel.clicked.connect(self.reject)
        self.next = QPushButton(tr("import" if importing else "send_code"))
        self.next.setProperty("variant", "primary")
        self.next.setDefault(True)
        self.next.clicked.connect(self.advance)
        row.addWidget(cancel)
        row.addWidget(self.next)
        layout.addLayout(row)
        self.setStyleSheet(build_workspace_qss(theme_data))
        polish_window(self, theme_data)

    def _details(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.source = QLineEdit()
        if self.importing:
            row = QHBoxLayout()
            choose = QPushButton(tr("choose"))
            choose.clicked.connect(self._choose)
            row.addWidget(self.source, 1)
            row.addWidget(choose)
            form.addRow(tr("file"), row)
        else:
            self.source.setPlaceholderText("+442079460958")
            form.addRow(tr("phone"), self.source)
        self.api_id, self.api_hash = QLineEdit(), QLineEdit()
        self.api_hash.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        form.addRow("API ID", self.api_id)
        form.addRow("API hash", self.api_hash)
        device = default_device()
        self.device = {name: QLineEdit(getattr(device, name)) for name in _DEVICE}
        for name, field in self.device.items():
            form.addRow(tr(name), field)
        return page

    def _step(self, name: str, hidden: bool) -> QLineEdit:
        page, field = QWidget(), QLineEdit()
        form = QFormLayout(page)
        if hidden:
            field.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(tr(name), field)
        self.stack.addWidget(page)
        return field

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("file"), "", "Session (*.session);;All files (*)")
        if path:
            self.source.setText(path)

    def _credentials(self) -> Credentials:
        api_id = self.api_id.text().strip()
        if not (api_id.isascii() and api_id.isdecimal()):
            raise TelegramError("api_keys")
        return Credentials(int(api_id), self.api_hash.text().strip(), Device(**{name: field.text().strip() for name, field in self.device.items()}))

    def advance(self) -> None:
        if self.job is not None:
            return
        step = self.stack.currentIndex()
        if step == 0:
            source = self.source.text().strip()
            if not source:
                self.source.setFocus()
                return
            try:
                credentials = self._credentials()
            except TelegramError as error:
                self._failed(error)
                return
            if self.importing:
                self._work(lambda: self.worker.import_session(source, credentials), self._finished)
            else:
                self._work(lambda: self.worker.request_code(source, credentials), self._code_sent)
        elif step == 1 and (code := self.code.text().strip()):
            self._work(lambda: self.worker.sign_in(code=code), self._signed)
        elif step == 2 and (password := self.password.text()):
            self._work(lambda: self.worker.sign_in(password=password), self._signed)

    def _work(self, work, done) -> None:
        self.next.setEnabled(False)
        self.stack.setEnabled(False)
        self.status.setText(tr("connecting"))
        self.start_job(work, done, self._failed)

    def _ready(self, message: str) -> None:
        self.next.setEnabled(True)
        self.stack.setEnabled(True)
        self.status.setText(message)

    def _failed(self, error: Exception) -> None:
        self._ready(error_text(error))

    def _code_sent(self, kind: str) -> None:
        self.stack.setCurrentIndex(1)
        self.next.setText(tr("continue"))
        self._ready(tr("code_app" if kind == "app" else "code_other"))
        self.code.setFocus()

    def _signed(self, account: dict | None) -> None:
        if account is not None:
            self._finished(account)
            return
        self.stack.setCurrentIndex(2)
        self._ready(tr("cloud_password_note"))
        self.password.setFocus()

    def _finished(self, account: dict) -> None:
        self.account = account
        self.accept()

    def done(self, result: int) -> None:
        if self.job is not None:
            self.worker.abort()
        self.stop_job()
        if self.account is None and not self.importing:
            self.worker.cancel_login()
        super().done(result)
