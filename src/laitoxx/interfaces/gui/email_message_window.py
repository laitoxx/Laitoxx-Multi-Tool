from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
)

from laitoxx.app.reporting import data_report
from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.email_message.parser import MessageError
from laitoxx.features.osint.email_message.service import analyze_file, analyze_message, clues
from laitoxx.interfaces.gui.design_system import build_workspace_qss
from laitoxx.interfaces.gui.email_message_view import MessageView
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.report_export import report_button
from laitoxx.interfaces.gui.secondary_windows import WindowHeader, polish_window
from laitoxx.interfaces.gui.worker import stop_and_detach_thread


def _t(key: str, **values) -> str:
    return translator.get(key, **values)


class _MessageThread(QThread):
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, source: Path | str, check_dns: bool, parent=None):
        super().__init__(parent)
        self.source, self.check_dns = source, check_dns

    def run(self) -> None:
        analyze = analyze_file if isinstance(self.source, Path) else analyze_message
        try:
            report = analyze(self.source, check_dns=self.check_dns)
        except MessageError as error:
            self.failed.emit(translator.get(f"em_error_{error.code}"))
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.completed.emit(report)


class EmailMessageWindow(QDialog):
    def __init__(self, parent=None, theme_data: dict | None = None):
        super().__init__(parent)
        self.theme_data = dict(theme_data or {})
        self.report: dict | None = None
        self._path: Path | None = None
        self._thread: _MessageThread | None = None
        self.setWindowTitle(_t("Email Analyzer"))
        self.setMinimumSize(900, 620)
        self.resize(1160, 800)
        self.setAcceptDrops(True)
        self._build_ui()
        self.update_theme(self.theme_data)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)
        root.addWidget(WindowHeader(_t("Email Analyzer"), _t("tool_desc_email_message"), "mail-open"))
        row = QHBoxLayout()
        self.open_button = QPushButton(_t("em_open"))
        self.open_button.setMinimumHeight(38)
        self.open_button.clicked.connect(self.choose_file)
        row.addWidget(self.open_button)
        self.check_dns = QCheckBox(_t("em_dns"))
        self.check_dns.setToolTip(_t("em_dns_hint"))
        row.addWidget(self.check_dns)
        row.addStretch(1)
        self.start_button = QPushButton(_t("em_analyze"))
        self.start_button.setProperty("variant", "primary")
        self.start_button.setMinimumHeight(38)
        self.start_button.clicked.connect(self.start)
        row.addWidget(self.start_button)
        root.addLayout(row)
        self.source = QPlainTextEdit()
        self.source.setPlaceholderText(_t("em_hint"))
        # I let the window accept dropped files, otherwise the editor inserts their path as text.
        self.source.setAcceptDrops(False)
        self.source.textChanged.connect(self._forget_file)
        self.view = MessageView()
        self.raw = QTextEdit()
        self.raw.setReadOnly(True)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.source, _t("em_tab_source"))
        self.tabs.addTab(self.view, _t("em_tab_overview"))
        self.tabs.addTab(self.raw, _t("di_raw_json"))
        root.addWidget(self.tabs, 1)
        footer = QHBoxLayout()
        self.status = QLabel(_t("em_hint"))
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        self.ioc_button = QPushButton(_t("em_to_ioc"))
        self.ioc_button.clicked.connect(self._to_extractor)
        self.graph_button = QPushButton(_t("uo_send_to_graph"))
        self.graph_button.clicked.connect(self._to_graph)
        for button in (self.ioc_button, self.graph_button):
            button.setEnabled(False)
            footer.addWidget(button)
        footer.addWidget(report_button(self, lambda: data_report("email_message", self.report)))
        root.addLayout(footer)

    def update_theme(self, theme_data: dict) -> None:
        self.theme_data = dict(theme_data or {})
        self.setStyleSheet(build_workspace_qss(self.theme_data))
        polish_window(self, self.theme_data)
        self.view.set_theme(self.theme_data)

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, _t("em_open"), "", _t("em_filter"))
        if path:
            self.open_file(path)

    def open_file(self, path: str) -> None:
        if self._thread is not None:
            return
        try:
            with open(path, "rb") as stream:
                preview = stream.read(200_000)
        except OSError as error:
            self.status.setText(_t("em_failed", error=str(error)))
            return
        self.source.setPlainText(preview.decode("utf-8", "replace"))
        # I keep the path, because the signature must be checked against the exact bytes of the file.
        self._path = Path(path)
        self.start()

    def _forget_file(self) -> None:
        self._path = None

    def dragEnterEvent(self, event) -> None:
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        path = next((url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()), "")
        if path:
            event.acceptProposedAction()
            self.open_file(path)

    def start(self) -> None:
        source = self._path or self.source.toPlainText()
        if self._thread is not None or not str(source).strip():
            return
        self.report = None
        self.raw.clear()
        self.view.show_placeholder(_t("em_running"))
        self._set_busy(True, _t("em_running"))
        self._thread = _MessageThread(source, self.check_dns.isChecked(), self)
        self._thread.completed.connect(self._completed)
        self._thread.failed.connect(self._failed)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.start()

    def _set_busy(self, busy: bool, message: str) -> None:
        for widget in (self.start_button, self.open_button, self.check_dns):
            widget.setEnabled(not busy)
        self.source.setReadOnly(busy)
        ready = not busy and self.report is not None and hasattr(self.parent(), "_add_entities_to_graph")
        self.ioc_button.setEnabled(ready)
        self.graph_button.setEnabled(ready)
        self.status.setText(message)

    def _completed(self, report: dict) -> None:
        self._thread, self.report = None, report
        self.view.show_report(report)
        self.raw.setPlainText(json.dumps(report, ensure_ascii=False, indent=2))
        self.tabs.setCurrentWidget(self.view)
        self._set_busy(False, _t("em_done"))

    def _failed(self, message: str) -> None:
        self._thread = None
        text = _t("em_failed", error=message)
        self.view.show_placeholder(text)
        self._set_busy(False, text)

    def _to_graph(self) -> None:
        if self.report:
            self.parent()._add_entities_to_graph(clues(self.report))

    def _to_extractor(self) -> None:
        if self.report:
            self.parent()._run_tool_with_input("IOC Extractor", "\n".join(entity.value for entity in clues(self.report)))
            self.parent().raise_()

    def closeEvent(self, event) -> None:
        if self._thread is not None:
            thread, self._thread = self._thread, None
            thread.finished.disconnect(thread.deleteLater)
            stop_and_detach_thread(thread, thread)
        super().closeEvent(event)
