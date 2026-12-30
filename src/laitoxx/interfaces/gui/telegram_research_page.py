from __future__ import annotations

import json
import re
import threading

from PyQt6.QtCore import Qt, QTime, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from laitoxx.app.reporting import data_report
from laitoxx.app.telegram_network import network_graph
from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.telegram.calls import MAX_MINUTES
from laitoxx.features.osint.telegram.clues import clues
from laitoxx.features.osint.telegram.network import MAX_PROFILES
from laitoxx.features.osint.telegram.service import TelegramWorker
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.report_export import report_button
from laitoxx.interfaces.gui.telegram_common import JobOwner, error_text, tr
from laitoxx.interfaces.gui.telegram_network_view import say
from laitoxx.interfaces.gui.telegram_photos_view import TelegramPhotos
from laitoxx.interfaces.gui.telegram_view import TelegramView
from laitoxx.interfaces.gui.telegram_wallets import TelegramWallets


class TelegramResearchPage(TelegramWallets, JobOwner, QWidget):
    progress, photo_progress = pyqtSignal(int, int), pyqtSignal(int, int)
    call_found = pyqtSignal(object)

    def __init__(self, worker: TelegramWorker, parent=None):
        super().__init__(parent)
        self.worker, self.report = worker, None
        self._cancel = threading.Event()
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        row = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItem(tr("mode_profile"), "profile")
        self.mode.addItem(tr("messages"), "messages")
        self.mode.addItem(tr("mode_network"), "network")
        self.mode.addItem(tr("photos"), "photos")
        self.mode.addItem(tr("mode_calls"), "calls")
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.target = QLineEdit()
        self.target.setPlaceholderText(tr("target"))
        self.target.returnPressed.connect(self.start)
        self.account = QComboBox()
        self.start_button = QPushButton(tr("start"))
        self.start_button.setProperty("variant", "primary")
        self.start_button.clicked.connect(self.toggle)
        for widget, stretch in ((self.mode, 0), (self.target, 1), (self.account, 0), (self.start_button, 0)):
            widget.setMinimumHeight(38)
            row.addWidget(widget, stretch)
        layout.addLayout(row)
        self.filters = QWidget()
        line = QHBoxLayout(self.filters)
        line.setContentsMargins(0, 0, 0, 0)
        self.query, self.author, self.limit = QLineEdit(), QLineEdit(), QSpinBox()
        self.query.setPlaceholderText(tr("query"))
        self.author.setPlaceholderText(tr("author"))
        self.limit.setRange(1, 500)
        self.limit.setValue(100)
        line.addWidget(self.query, 2)
        line.addWidget(self.author, 1)
        line.addWidget(QLabel(tr("limit")))
        line.addWidget(self.limit)
        layout.addWidget(self.filters)
        layout.addWidget(self._network_options())
        layout.addWidget(self._call_options())
        self.call_found.connect(self._call_found)
        self.progress.connect(lambda done, limit: self.status.setText(tr("progress", done=done, limit=limit)))
        self.photo_progress.connect(lambda done, limit: self.status.setText(tr("photo_progress", done=done, limit=limit)))
        self.view, self.raw, self.tabs = TelegramView(), QTextEdit(), QTabWidget()
        self.raw.setReadOnly(True)
        self.photos = TelegramPhotos()
        self.tabs.addTab(self.view, tr("result"))
        self.tabs.addTab(self.photos, tr("photos"))
        self.tabs.setTabVisible(1, False)
        self.tabs.addTab(self.raw, translator.get("di_raw_json"))
        layout.addWidget(self.tabs, 1)
        footer = QHBoxLayout()
        self.status = QLabel()
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        self.graph = QPushButton(translator.get("uo_send_to_graph"))
        self.graph.setEnabled(False)
        self.graph.clicked.connect(self._to_graph)
        footer.addWidget(self.status, 1)
        footer.addWidget(self._wallet_button())
        footer.addWidget(self.graph)
        footer.addWidget(report_button(self, lambda: data_report("telegram", self.report)))
        layout.addLayout(footer)
        self._mode_changed()

    def _network_options(self) -> QWidget:
        self.options, self.compared = QWidget(), QLineEdit()
        self.depth, self.profiles = QComboBox(), QSpinBox()
        self.compared.setPlaceholderText(tr("compared"))
        for depth in (1, 2, 3):
            self.depth.addItem(tr(f"depth_{depth}"), depth)
        self.depth.setCurrentIndex(1)
        self.links = QCheckBox(tr("use_links"))
        self.links.setChecked(True)
        self.links.setToolTip(tr("use_links_tip"))
        self.profiles.setRange(1, MAX_PROFILES)
        self.profiles.setValue(60)
        line = QHBoxLayout(self.options)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.compared, 1)
        line.addWidget(self.depth)
        line.addWidget(self.links)
        line.addWidget(QLabel(tr("profiles_limit")))
        line.addWidget(self.profiles)
        return self.options

    def _call_options(self) -> QWidget:
        self.watch, self.minutes = QWidget(), QSpinBox()
        self.minutes.setRange(1, MAX_MINUTES)
        self.minutes.setValue(15)
        line = QHBoxLayout(self.watch)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(QLabel(tr("minutes")))
        line.addWidget(self.minutes)
        line.addStretch(1)
        return self.watch

    def _call_found(self, report: dict) -> None:
        if self.job is not None:
            self.view.show_report(report)

    def show_accounts(self, accounts: list[dict]) -> None:
        self.account.clear()
        for item in accounts:
            self.account.addItem(item["name"] or item["id"], item["id"])
        self.start_button.setEnabled(bool(accounts))

    def _mode_changed(self) -> None:
        self.filters.setVisible(self.mode.currentData() == "messages")
        self.options.setVisible(self.mode.currentData() == "network")
        self.watch.setVisible(self.mode.currentData() == "calls")
        calls = self.mode.currentData() == "calls"
        self.target.setEnabled(not calls)
        self.target.setPlaceholderText(tr("call_target" if calls else "target"))
        if self.job is None:
            self._show_note()

    def _show_note(self) -> None:
        calls = self.mode.currentData() == "calls"
        self.status.setText(tr("calls_note" if calls else "quiet_note"))
        self.start_button.setText(tr("call_wait" if calls else "start"))

    def toggle(self) -> None:
        if self.job is not None:
            self._cancel.set()
        else:
            self.start()

    def start(self) -> None:
        target, account = self.target.text().strip(), self.account.currentData()
        if self.job is not None or not account or not (target or self.mode.currentData() == "calls"):
            return
        self.report = None
        self._cancel.clear()
        self.raw.clear()
        self.photos.forget()
        self.tabs.setTabVisible(1, False)
        self.view.show_placeholder(tr("connecting"))
        self.graph.setEnabled(False)
        self._show_wallets()
        self.start_button.setText(tr("cancel"))
        if self.mode.currentData() == "profile":
            work = lambda: self.worker.profile(target, account, self._cancel.is_set)  # noqa: E731
        elif self.mode.currentData() == "network":
            compared = [item for item in re.split(r"[\s,;]+", self.compared.text()) if item]
            depth, profiles, links = self.depth.currentData(), self.profiles.value(), self.links.isChecked()
            work = lambda: self.worker.network(  # noqa: E731
                target, compared, depth, profiles, account, self._cancel.is_set, self.progress.emit, links=links, pictures=True)
        elif self.mode.currentData() == "photos":
            work = lambda: self.worker.photos(target, account, self._cancel.is_set, self.photo_progress.emit, True)  # noqa: E731
        elif self.mode.currentData() == "calls":
            seconds = self.minutes.value() * 60
            self.status.setText(tr("waiting_call", time=QTime.currentTime().addSecs(seconds).toString("HH:mm")))
            self.view.show_placeholder(tr("waiting_call_hint"))
            work = lambda: self.worker.calls(seconds, account, self._cancel.is_set, self.call_found.emit)  # noqa: E731
        else:
            query, author, limit = self.query.text(), self.author.text(), self.limit.value()
            work = lambda: self.worker.messages(target, query, author, limit, account, self._cancel.is_set)  # noqa: E731
        self.start_job(work, self._done, self._failed)

    def _done(self, report: dict) -> None:
        self.report = report
        self.view.show_report(report)
        self._show_wallets()
        shown = {key: value for key, value in report.items() if key != "pictures"}
        self.raw.setPlainText(json.dumps(shown, ensure_ascii=False, indent=2))
        if "photo_summary" in report:
            self.photos.show_report(report, report["pictures"])
            self.tabs.setTabVisible(1, True)
        known = not {"photo_summary", "calls"} & set(report) and hasattr(self.window().parent(), "_add_entities_to_graph")
        self.graph.setEnabled("people" in report or known)
        self._show_note()

    def _failed(self, error: Exception) -> None:
        self.view.show_placeholder(error_text(error))
        self._show_note()

    def _to_graph(self) -> None:
        if self.report and "people" in self.report:
            from laitoxx.interfaces.gui.graph_editor import GraphEditorWindow

            editor = GraphEditorWindow(self.window(), theme_data=getattr(self.window(), "theme_data", None) or {})
            editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            editor.set_graph(network_graph(self.report, say))
            editor.show()
        elif self.report:
            self.window().parent()._add_entities_to_graph(clues(self.report))

    def stop(self) -> None:
        self._cancel.set()
        if self.job is not None:
            self.worker.abort()
        self.stop_job()
        self.photos.forget()
