from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from laitoxx.features.osint.leakosint import load_config

from .design_system import resolved_theme
from .leakosint_profile import LeakProfileMixin
from .leakosint_widgets import (
    DatabaseCard,
    FitHeightWidget,
    IconLabel,
    StatTile,
    _category_icon,
    _t,
    panel_stylesheet,
)
from .leakosint_workers import LeakGeocodeWorker, LeakOsintWorker
from .vector_icons import icon, icon_color

__all__ = ["LeakGeocodeWorker", "LeakOsintPanel", "IconLabel"]


class LeakOsintPanel(LeakProfileMixin, QWidget):
    report_changed = pyqtSignal(object)
    settings_requested = pyqtSignal()

    def __init__(self, parent=None, *, context: str = "generic"):
        super().__init__(parent)
        self.context = context
        self.theme = resolved_theme({})
        self.theme_data: dict = {}
        self.report = None
        self.history: list = []
        self.worker: LeakOsintWorker | None = None
        self.cards: list[DatabaseCard] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.back_button = QPushButton(_t("lk_back"))
        self.back_button.setIcon(icon("chevron"))
        self.back_button.clicked.connect(self.go_back)
        self.back_button.hide()
        bar.addWidget(self.back_button)
        self.status_icon = IconLabel("leak", self.theme["accent_color"], 18)
        bar.addWidget(self.status_icon)
        self.status = QLabel(_t("lk_idle"))
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        bar.addWidget(self.status, 1)
        self.settings_button = QPushButton(_t("lk_open_settings"))
        self.settings_button.clicked.connect(self.settings_requested.emit)
        bar.addWidget(self.settings_button)
        self.export_button = QPushButton(_t("lk_export"))
        self.export_button.clicked.connect(self.export_report)
        self.export_button.setEnabled(False)
        bar.addWidget(self.export_button)
        from .report_export import report_button

        self.report_button = report_button(self, self.build_report)
        bar.addWidget(self.report_button)
        root.addLayout(bar)

        metrics = QHBoxLayout()
        metrics.setSpacing(8)
        self.metrics = {
            "databases": StatTile(_t("lk_metric_databases"), "leak"),
            "records": StatTile(_t("lk_metric_records"), "database"),
            "hidden": StatTile(_t("lk_metric_hidden"), "lock"),
            "left": StatTile(_t("lk_metric_left"), "key"),
        }
        for card in self.metrics.values():
            metrics.addWidget(card, 1)
        root.addLayout(metrics)

        splitter = QSplitter()
        splitter.setChildrenCollapsible(False)
        profile_scroll = QScrollArea()
        profile_scroll.setWidgetResizable(True)
        profile_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        profile_scroll.setMinimumWidth(260)
        self.profile = FitHeightWidget()
        self.profile_layout = QVBoxLayout(self.profile)
        self.profile_layout.setContentsMargins(0, 0, 6, 0)
        self.profile_layout.setSpacing(10)
        profile_scroll.setWidget(self.profile)
        splitter.addWidget(profile_scroll)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(6)
        filters = QHBoxLayout()
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText(_t("lk_filter_placeholder"))
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.textChanged.connect(self.apply_filter)
        filters.addWidget(self.filter_input, 1)
        self.category_filter = QComboBox()
        self.category_filter.addItem(_t("lk_all_categories"), "")
        for category in ("person", "phone", "email", "address", "date", "social", "work", "vehicle", "finance", "document", "network"):
            self.category_filter.addItem(icon(_category_icon(category)), _t("lk_cat_" + category), category)
        self.category_filter.currentIndexChanged.connect(self.apply_filter)
        filters.addWidget(self.category_filter)
        self.expand_button = QPushButton(_t("lk_expand_all"))
        self.expand_button.clicked.connect(self.toggle_all)
        filters.addWidget(self.expand_button)
        right_layout.addLayout(filters)
        self.db_scroll = QScrollArea()
        self.db_scroll.setWidgetResizable(True)
        self.db_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.db_host = FitHeightWidget()
        self.db_layout = QVBoxLayout(self.db_host)
        self.db_layout.setContentsMargins(0, 0, 6, 0)
        self.db_layout.setSpacing(8)
        self.db_layout.addStretch(1)
        self.db_scroll.setWidget(self.db_host)
        right_layout.addWidget(self.db_scroll, 1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([340, 560])
        root.addWidget(splitter, 1)
        self.refresh_configuration()

    def refresh_configuration(self) -> None:
        configured = load_config().configured
        self.settings_button.setVisible(not configured)
        if not configured and self.report is None:
            self._set_status("lk_not_configured", "warning")
            self._show_empty(_t("lk_not_configured_hint"))
        elif self.report is None and self.worker is None:
            self._set_status("lk_idle", "accent")
            self._show_empty(_t("lk_idle_hint"))
        left = load_config().requests_left
        if left is not None and self.report is None:
            self.metrics["left"].value.setText(str(left))

    def update_theme(self, theme_data: dict) -> None:
        self.theme_data = dict(theme_data or {})
        self.theme = resolved_theme(self.theme_data)
        t = self.theme
        self.setStyleSheet(panel_stylesheet(t))
        for tile in self.metrics.values():
            tile.set_color(t["accent_color"])
        self.status_icon.set_icon("leak", t["accent_color"])
        if self.report is not None:
            self.show_report(self.report, push=False)

    def _set_status(self, key: str, tone: str, **kwargs) -> None:
        self.status.setText(_t(key, **kwargs))
        color = self.theme.get(f"{tone}_color", self.theme["accent_color"])
        self.status.setStyleSheet(f"color: {icon_color(color).name()};" if tone in {"danger", "warning"} else "")

    def _clear(self) -> None:
        for card in self.cards:
            card.hide()
            card.setParent(None)
            card.deleteLater()
        self.cards = []
        while self.profile_layout.count():
            item = self.profile_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _show_empty(self, text: str) -> None:
        self._clear()
        for card in self.metrics.values():
            card.value.setText("-")
        frame = QFrame()
        frame.setObjectName("LeakProfileCard")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.addWidget(IconLabel("leak", self.theme["accent_color"], 32), 0, Qt.AlignmentFlag.AlignHCenter)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setObjectName("Muted")
        layout.addWidget(label)
        self.profile_layout.addWidget(frame)
        self.profile_layout.addStretch(1)

    def is_running(self) -> bool:
        return self.worker is not None

    def run(self, query: str, *, push: bool = True) -> bool:
        config = load_config()
        if not config.configured:
            self.refresh_configuration()
            return False
        self.cancel()
        if push and self.report is not None:
            self.history.append(self.report)
        self._set_status("lk_searching", "accent", query=query)
        self._show_empty(_t("lk_searching_hint"))
        self.export_button.setEnabled(False)
        worker = LeakOsintWorker(query)
        worker.ready.connect(self._on_ready)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(lambda w=worker: self._worker_finished(w))
        self.worker = worker
        worker.launch()
        return True

    def cancel(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            self.worker = None

    def _worker_finished(self, worker) -> None:
        if self.worker is worker:
            self.worker = None

    def _on_ready(self, report) -> None:
        if self.sender() is not self.worker:
            return
        self.worker = None
        self.show_report(report, push=False)
        self.report_changed.emit(report)

    def _on_failed(self, code: str, message: str) -> None:
        if self.sender() is not self.worker:
            return
        self.worker = None
        key = {
            "invalid_token": "lk_error_token",
            "rate_limited": "lk_error_rate",
            "timeout": "lk_error_timeout",
            "network": "lk_error_network",
            "unavailable": "lk_error_unavailable",
        }.get(code, "lk_error_generic")
        self._set_status(key, "danger", message=message[:200])
        self._show_empty(message[:300])
        if self.history:
            self.back_button.show()

    def show_report(self, report, *, push: bool = False) -> None:
        if push and self.report is not None:
            self.history.append(self.report)
        self.report = report
        self.back_button.setVisible(bool(self.history))
        self.settings_button.hide()
        self._clear()
        self.export_button.setEnabled(True)
        if report.found:
            self._set_status("lk_status_found", "accent", query=report.query, databases=len(report.databases))
        else:
            self._set_status("lk_status_empty", "text_secondary", query=report.query)
        self.metrics["databases"].value.setText(str(len(report.databases)))
        self.metrics["records"].value.setText(str(report.record_count))
        self.metrics["hidden"].value.setText(str(report.hidden))
        self.metrics["left"].value.setText("-" if report.requests_left is None else str(report.requests_left))
        hidden_color = self.theme["warning_color"] if report.hidden else ""
        self.metrics["hidden"].value.setStyleSheet(f"color: {hidden_color};" if hidden_color else "")
        self._build_profile(report)
        for index, database in enumerate(report.databases):
            card = DatabaseCard(self, database, expanded=index < 2)
            self.cards.append(card)
            self.db_layout.insertWidget(self.db_layout.count() - 1, card)
        if not report.databases:
            self._show_empty(_t("lk_nothing_found"))
        self.apply_filter()
