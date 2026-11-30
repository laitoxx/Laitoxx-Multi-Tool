from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.paths import REPORTS_DIR
from laitoxx.features.osint.minecraft import MinecraftOptions, MinecraftSearchService
from laitoxx.features.osint.minecraft.identity import normalize_query
from laitoxx.interfaces.gui.design_system import build_workspace_qss
from laitoxx.interfaces.gui.minecraft_options import MinecraftOptionsDialog
from laitoxx.interfaces.gui.minecraft_views import MinecraftViewsMixin, make_table
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.secondary_windows import WindowHeader, polish_window
from laitoxx.interfaces.gui.worker import stop_and_detach_thread
from laitoxx.shared.execution import JobControl


def _t(key: str, **kwargs) -> str:
    return translator.get(key, **kwargs)


class _SearchThread(QThread):
    progress = pyqtSignal(object)
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, query: str, options: MinecraftOptions, parent=None):
        super().__init__(parent)
        self.query, self.options, self.control = query, options, JobControl()

    def cancel(self) -> None:
        self.control.cancel()

    def run(self) -> None:
        try:
            service = MinecraftSearchService(self.options, self.control, self.progress.emit)
            self.completed.emit(service.search(self.query))
        except Exception as error:
            self.failed.emit(str(error))


class MinecraftWindow(MinecraftViewsMixin, QDialog):
    def __init__(self, parent=None, theme_data: dict | None = None):
        super().__init__(parent)
        self.theme_data = dict(theme_data or {})
        self.report = None
        self.options = MinecraftOptions()
        self._thread: _SearchThread | None = None
        self.setWindowTitle(_t("Minecraft Nickname Search"))
        self.setMinimumSize(1040, 680)
        self.resize(1320, 840)
        self._build_ui()
        self.update_theme(self.theme_data)

    def _build_ui(self) -> None:
        from laitoxx.interfaces.gui.report_export import report_button

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)
        root.addWidget(WindowHeader(_t("Minecraft Nickname Search"), _t("mc_subtitle"), "gaming"))
        bar = QFrame()
        bar.setObjectName("PanelSurface")
        row = QHBoxLayout(bar)
        self.input = QLineEdit()
        self.input.setPlaceholderText(_t("mc_placeholder"))
        self.input.returnPressed.connect(self.start_search)
        row.addWidget(self.input, 1)
        self.search_button = QPushButton(_t("mc_search"))
        self.search_button.setProperty("variant", "primary")
        self.search_button.clicked.connect(self.start_search)
        self.stop_button = QPushButton(_t("mc_stop"))
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.cancel_search)
        options = QPushButton(_t("mc_options"))
        options.clicked.connect(self.edit_options)
        export = QPushButton(_t("mc_export_json"))
        export.clicked.connect(self.export_json)
        for widget in (self.search_button, self.stop_button, options, export, report_button(self, self.build_report)):
            row.addWidget(widget)
        root.addWidget(bar)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        root.addWidget(self.progress)
        self.status = QLabel(_t("mc_idle"))
        self.status.setObjectName("Muted")
        root.addWidget(self.status)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        side = QFrame()
        side.setObjectName("PanelSurface")
        side_layout = QVBoxLayout(side)
        self.skin_label = QLabel()
        self.skin_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.skin_label.setMinimumHeight(250)
        side_layout.addWidget(self.skin_label)
        self.identity_label = QLabel(_t("mc_no_identity"))
        self.identity_label.setWordWrap(True)
        self.identity_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        side_layout.addWidget(self.identity_label)
        side_layout.addStretch()
        splitter.addWidget(side)
        self.tabs = QTabWidget()
        self.tab_pages, self.tab_labels = {}, {}
        specs = [("servers", ["mc_col_server", "mc_col_address", "mc_col_last_seen", "mc_col_hours", "mc_col_online", "mc_col_players", "mc_col_version", "mc_col_present", "mc_col_alias"]),
                 ("profiles", ["mc_col_site", "mc_col_category", "URL", "mc_col_fields"]),
                 ("sanctions", ["mc_col_network", "mc_col_type", "mc_col_reason", "mc_col_staff", "mc_col_date", "mc_col_expires", "mc_col_active"]),
                 ("discord", ["Discord ID", "mc_col_username", "mc_col_display", "mc_col_created", "mc_col_source", "mc_col_confidence"]),
                 ("network", ["mc_col_address", "IP", "mc_col_software", "mc_col_favicon", "mc_col_ports", "CVE"]),
                 ("correlations", ["mc_col_subject", "mc_col_relation", "mc_col_confidence", "mc_col_evidence"]),
                 ("pivots", ["mc_col_type", "mc_col_label", "URL"]),
                 ("sources", ["mc_col_source", "mc_col_state"])]
        for key, headers in specs:
            table = make_table([_t(name) if name.startswith("mc_") else name for name in headers])
            setattr(self, f"{key}_table", table)
            self.tab_pages[key], self.tab_labels[key] = table, _t(f"mc_tab_{key}")
            self.tabs.addTab(table, self.tab_labels[key])
            if key == "profiles":
                self._add_capes_tab()
        self.pivots_table.cellDoubleClicked.connect(lambda row, _c: self._open_url(self.pivots_table.item(row, 2)))
        self.profiles_table.cellDoubleClicked.connect(lambda row, _c: self._open_url(self.profiles_table.item(row, 2)))
        self.correlation_table = self.correlations_table
        self.correlation_table.cellDoubleClicked.connect(self._investigate)
        splitter.addWidget(self.tabs)
        splitter.setSizes([300, 1000])
        root.addWidget(splitter, 1)
        note = QLabel(_t("mc_note"))
        note.setWordWrap(True)
        note.setObjectName("Muted")
        root.addWidget(note)

    def _add_capes_tab(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        holder = QWidget()
        self.capes_layout = QVBoxLayout(holder)
        scroll.setWidget(holder)
        self.tabs.addTab(scroll, _t("mc_tab_cosmetics"))

    def _open_url(self, item) -> None:
        if item and item.text().startswith(("http://", "https://")):
            QDesktopServices.openUrl(QUrl(item.text()))

    def _investigate(self, row: int, _column: int) -> None:
        item = self.correlation_table.item(row, 0)
        if item is None or self._thread is not None:
            return
        # I only pivot to a correlated account after explicit confirmation, never automatically.
        answer = QMessageBox.question(self, _t("Minecraft Nickname Search"), _t("mc_investigate_confirm", name=item.text()))
        if answer == QMessageBox.StandardButton.Yes:
            self.input.setText(item.text())
            self.start_search()

    def edit_options(self) -> None:
        dialog = MinecraftOptionsDialog(self.options, self, self.theme_data)
        if dialog.exec():
            self.options = dialog.options()

    def start_search(self) -> None:
        if self._thread is not None:
            return
        try:
            normalize_query(self.input.text())
        except ValueError as error:
            QMessageBox.warning(self, _t("Minecraft Nickname Search"), str(error))
            return
        self.search_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.progress.setValue(0)
        self.status.setText(_t("mc_running", query=self.input.text().strip()))
        self._thread = _SearchThread(self.input.text().strip(), self.options, self)
        self._thread.progress.connect(self._progress)
        self._thread.completed.connect(self._completed)
        self._thread.failed.connect(self._failed)
        self._thread.start()

    def cancel_search(self) -> None:
        if self._thread is not None:
            self._thread.cancel()
            self.stop_button.setEnabled(False)
            self.status.setText(_t("mc_cancelling"))

    def _progress(self, event) -> None:
        self.progress.setMaximum(max(event.total, 1))
        self.progress.setValue(event.completed)
        self.status.setText(_t(f"mc_phase_{event.phase}") if event.phase != "done" else event.message)

    def _finish(self) -> None:
        self._thread = None
        self.search_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    def _completed(self, report) -> None:
        self._finish()
        self.report = report
        self.progress.setValue(self.progress.maximum())
        self._populate(report)
        if report.cancelled:
            self.status.setText(_t("mc_cancelled"))

    def _failed(self, message: str) -> None:
        self._finish()
        self.status.setText(message)
        QMessageBox.warning(self, _t("Minecraft Nickname Search"), message)

    def build_report(self):
        from laitoxx.app.reporting import data_report

        return data_report("minecraft", self.report.to_dict()) if self.report is not None else None

    def export_json(self) -> None:
        if self.report is None:
            return
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        default = REPORTS_DIR / f"minecraft-{self.report.query}.json"
        path, _ = QFileDialog.getSaveFileName(self, _t("mc_export_json"), str(default), "JSON (*.json)")
        if path:
            Path(path).write_text(json.dumps(self.report.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    def update_theme(self, theme_data: dict) -> None:
        self.theme_data = dict(theme_data or {})
        self.setStyleSheet(build_workspace_qss(self.theme_data))
        polish_window(self, self.theme_data)

    def closeEvent(self, event) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.cancel()
            stop_and_detach_thread(self._thread, self._thread)
            self._thread = None
        super().closeEvent(event)
