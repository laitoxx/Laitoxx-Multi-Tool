from __future__ import annotations

import json

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
)

from laitoxx.app.reporting import data_report
from laitoxx.core.localization.i18n import translator
from laitoxx.features.web_audit.site_passport.service import collect_site_passport
from laitoxx.interfaces.gui.design_system import build_workspace_qss
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.report_export import report_button
from laitoxx.interfaces.gui.secondary_windows import WindowHeader, polish_window
from laitoxx.interfaces.gui.site_passport_view import PassportView
from laitoxx.interfaces.gui.worker import stop_and_detach_thread
from laitoxx.shared.execution import JobControl, OperationCancelled


def _t(key: str, **values) -> str:
    return translator.get(key, **values)


class _PassportThread(QThread):
    progress = pyqtSignal(object)
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, url: str, deep: bool, parent=None):
        super().__init__(parent)
        self.url, self.deep = url, deep
        self.control = JobControl()

    def cancel(self) -> None:
        self.control.cancel()

    def run(self) -> None:
        try:
            passport = collect_site_passport(self.url, deep=self.deep, progress=self.progress.emit, control=self.control)
        except OperationCancelled:
            self.cancelled.emit()
        except Exception as error:
            if self.control.cancelled:
                self.cancelled.emit()
            else:
                self.failed.emit(str(error))
        else:
            self.completed.emit(passport)


class SitePassportWindow(QDialog):
    def __init__(self, parent=None, theme_data: dict | None = None):
        super().__init__(parent)
        self.theme_data = dict(theme_data or {})
        self.passport: dict | None = None
        self._thread: _PassportThread | None = None
        self.setWindowTitle(_t("Site Passport"))
        self.setMinimumSize(900, 620)
        self.resize(1160, 800)
        self._build_ui()
        self.update_theme(self.theme_data)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)
        root.addWidget(WindowHeader(_t("Site Passport"), _t("tool_desc_passport"), "shield"))
        row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(_t("ws_target").rstrip(":"))
        self.url_input.setClearButtonEnabled(True)
        self.url_input.setMinimumHeight(38)
        self.url_input.returnPressed.connect(self.start)
        row.addWidget(self.url_input, 1)
        self.start_button = QPushButton(_t("sp_start"))
        self.start_button.setProperty("variant", "primary")
        self.start_button.setMinimumHeight(38)
        self.start_button.clicked.connect(self.start)
        row.addWidget(self.start_button)
        self.stop_button = QPushButton(_t("wc_stop"))
        self.stop_button.setEnabled(False)
        self.stop_button.setMinimumHeight(38)
        self.stop_button.clicked.connect(self.stop)
        row.addWidget(self.stop_button)
        root.addLayout(row)
        self.deep = QCheckBox(_t("sp_deep"))
        self.deep.setToolTip(_t("sp_deep_hint"))
        self.deep.setChecked(True)
        root.addWidget(self.deep)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setTextVisible(False)
        root.addWidget(self.progress)
        self.view = PassportView()
        self.raw = QTextEdit()
        self.raw.setReadOnly(True)
        tabs = QTabWidget()
        tabs.addTab(self.view, _t("Site Passport"))
        tabs.addTab(self.raw, _t("di_raw_json"))
        root.addWidget(tabs, 1)
        footer = QHBoxLayout()
        self.status = QLabel(_t("sp_ready"))
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        footer.addWidget(report_button(self, lambda: data_report("site_passport", self.passport)))
        root.addLayout(footer)

    def update_theme(self, theme_data: dict) -> None:
        self.theme_data = dict(theme_data or {})
        self.setStyleSheet(build_workspace_qss(self.theme_data))
        polish_window(self, self.theme_data)
        self.view.set_theme(self.theme_data)

    def start(self) -> None:
        url = self.url_input.text().strip()
        if self._thread is not None or not url:
            return
        self.passport = None
        self.raw.clear()
        self.view.show_placeholder(_t("sp_running"))
        self.status.setText(_t("sp_running"))
        self.progress.setRange(0, 0)
        self._thread = _PassportThread(url, self.deep.isChecked(), self)
        self._thread.progress.connect(self._advance)
        self._thread.completed.connect(self._completed)
        self._thread.failed.connect(self._failed)
        self._thread.cancelled.connect(self._cancelled)
        self._thread.finished.connect(self._thread.deleteLater)
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread is not None:
            self.stop_button.setEnabled(False)
            self._thread.cancel()

    def _advance(self, event) -> None:
        if event.total:
            self.progress.setRange(0, event.total)
            self.progress.setValue(event.completed)

    def _finish(self, message: str, value: int = 0) -> None:
        self._thread = None
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(value)
        self.status.setText(message)

    def _completed(self, passport: dict) -> None:
        self.passport = passport
        self.view.show_report(passport)
        self.raw.setPlainText(json.dumps(passport, ensure_ascii=False, indent=2))
        self._finish(_t("sp_incomplete") if passport["errors"] else _t("sp_done"), 1)

    def _failed(self, message: str) -> None:
        text = _t("sp_failed", error=message)
        self.view.show_placeholder(text)
        self._finish(text)

    def _cancelled(self) -> None:
        self.view.show_placeholder()
        self._finish(_t("sp_cancelled"))

    def closeEvent(self, event) -> None:
        if self._thread is not None:
            thread, self._thread = self._thread, None
            thread.finished.disconnect(thread.deleteLater)
            stop_and_detach_thread(thread, thread)
        super().closeEvent(event)
