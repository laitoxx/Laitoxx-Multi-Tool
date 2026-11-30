from __future__ import annotations

import html
import re
import time

from PyQt6.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.theme_palette import rgb
from laitoxx.features.web_audit.crawler import CrawlConfig, crawl_website
from laitoxx.features.web_audit.crawler.export import export_crawl_report
from laitoxx.interfaces.gui.design_system import build_workspace_qss, resolved_theme
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.secondary_windows import MetricCard, WindowHeader, polish_window
from laitoxx.interfaces.gui.worker import stop_and_detach_thread
from laitoxx.shared.execution import JobControl


def _t(key: str, fallback: str) -> str:
    value = translator.get(key)
    return fallback if not value or value == key else value


def _hex(color: str) -> str:
    return "#" + "".join(f"{channel:02x}" for channel in rgb(color))


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


def _size(value: int) -> str:
    if not value:
        return ""
    if value < 1024:
        return f"{value} B"
    if value < 1024 * 1024:
        return f"{value / 1024:.1f} KB"
    return f"{value / 1024 / 1024:.1f} MB"


class _SortItem(QTableWidgetItem):
    def __lt__(self, other):
        left = self.data(Qt.ItemDataRole.UserRole + 1)
        right = other.data(Qt.ItemDataRole.UserRole + 1)
        if left is not None and right is not None:
            return left < right
        return super().__lt__(other)


class _CrawlerWorker(QObject):
    progress = pyqtSignal(object)
    page = pyqtSignal(object)
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, config: CrawlConfig, control: JobControl) -> None:
        super().__init__()
        self.config = config
        self.control = control

    @pyqtSlot()
    def run(self) -> None:
        try:
            report = crawl_website(
                self.config,
                progress=self.progress.emit,
                control=self.control,
                page_callback=self.page.emit,
            )
            self.completed.emit(report)
        except Exception as error:
            self.failed.emit(str(error))


class WebCrawlerWindow(QDialog):
    COLUMNS = ("status", "source", "depth", "url", "title", "type", "size", "time", "notes")

    def __init__(self, parent=None, theme_data=None) -> None:
        super().__init__(parent)
        self.theme_data = theme_data or {}
        self._theme = resolved_theme(self.theme_data)
        self._thread: QThread | None = None
        self._worker: _CrawlerWorker | None = None
        self._control: JobControl | None = None
        self._report = None
        self._pages = []
        self._started_monotonic = 0.0
        self._queue_count = 0
        self.setWindowTitle(_t("wc_title", "Web Crawler"))
        self.resize(1240, 820)
        self._build_ui()
        self.update_theme(self.theme_data)

    def _spin(self, minimum, maximum, value, prefix, suffix="", decimals=None):
        widget = QDoubleSpinBox() if decimals is not None else QSpinBox()
        if decimals is not None:
            widget.setDecimals(decimals)
        widget.setRange(minimum, maximum)
        widget.setValue(value)
        widget.setPrefix(prefix + ": ")
        if suffix:
            widget.setSuffix(suffix)
        return widget

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)
        root.addWidget(
            WindowHeader(
                _t("Web Crawler", "Web Crawler"),
                _t("wc_workspace_hint", "Explore pages, links and site structure"),
                "crawler",
            )
        )

        target_row = QHBoxLayout()
        target_row.setSpacing(8)
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(translator.get("ws_target").rstrip(":"))
        self.url_input.setClearButtonEnabled(True)
        self.url_input.setMinimumHeight(38)
        self.url_input.returnPressed.connect(self.start_crawl)
        target_row.addWidget(self.url_input, 1)
        self.start_button = QPushButton(_t("wc_start", "Start"))
        self.start_button.setProperty("variant", "primary")
        self.start_button.setMinimumHeight(38)
        self.start_button.clicked.connect(self.start_crawl)
        self.pause_button = QPushButton(_t("wc_pause", "Pause"))
        self.pause_button.setEnabled(False)
        self.pause_button.setMinimumHeight(38)
        self.pause_button.clicked.connect(self.toggle_pause)
        self.stop_button = QPushButton(_t("wc_stop", "Stop"))
        self.stop_button.setEnabled(False)
        self.stop_button.setMinimumHeight(38)
        self.stop_button.clicked.connect(self.stop_crawl)
        for button in (self.start_button, self.pause_button, self.stop_button):
            target_row.addWidget(button)
        root.addLayout(target_row)

        options = QFrame()
        options.setObjectName("ToolOptions")
        grid = QGridLayout(options)
        grid.setContentsMargins(10, 8, 10, 8)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        self.max_pages = self._spin(1, 10000, 200, _t("wc_pages", "Pages"))
        self.max_depth = self._spin(0, 50, 4, _t("wc_depth", "Depth"))
        self.concurrency = self._spin(1, 50, 8, _t("wc_workers", "Workers"))
        self.delay = self._spin(0, 10, 0.05, _t("wc_delay", "Delay"), " s", 2)
        self.timeout = self._spin(1, 120, 10, _t("wc_timeout", "Timeout"), " s", 1)
        self.max_size = self._spin(1, 100, 2, _t("wc_max_size", "Max response"), " MB")
        self.max_scripts = self._spin(0, 500, 40, _t("wc_max_scripts", "JS files"))
        self.scope = QComboBox()
        self.scope.addItem(_t("wc_scope_host", "Current host"), "host")
        self.scope.addItem(_t("wc_scope_subdomains", "Host and subdomains"), "subdomains")
        self.query_policy = QComboBox()
        self.query_policy.addItem(_t("wc_query_normalize", "Normalize query"), "sort")
        self.query_policy.addItem(_t("wc_query_drop", "Drop query"), "drop")
        self.query_policy.addItem(_t("wc_query_keep", "Keep query"), "keep")
        for column, widget in enumerate(
            (self.max_pages, self.max_depth, self.concurrency, self.delay, self.timeout, self.max_size, self.max_scripts)
        ):
            grid.addWidget(widget, 0, column)
            grid.setColumnStretch(column, 1)
        self.robots = QCheckBox(_t("wc_respect_robots", "Respect robots.txt"))
        self.robots.setChecked(True)
        self.robots.setToolTip(
            _t("wc_robots_hint", "The start URL is always fetched. Discovered links disallowed by robots.txt are skipped.")
        )
        self.sitemap = QCheckBox(_t("wc_use_sitemap", "Use sitemap"))
        self.sitemap.setChecked(True)
        self.analyze_js = QCheckBox(_t("wc_analyze_js", "Analyze JavaScript"))
        self.analyze_js.setChecked(True)
        self.analyze_js.setToolTip(
            _t("wc_analyze_js_hint", "Download site scripts and extract API endpoints, hidden routes and leaked keys.")
        )
        self.follow_js = QCheckBox(_t("wc_follow_js", "Probe JS routes"))
        self.follow_js.setChecked(True)
        self.follow_js.setToolTip(_t("wc_follow_js_hint", "Request paths found in JavaScript to check whether they exist."))
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.scope)
        row.addWidget(self.query_policy)
        for widget in (self.robots, self.sitemap, self.analyze_js, self.follow_js):
            row.addWidget(widget)
        row.addStretch()
        grid.addLayout(row, 1, 0, 1, 7)
        root.addWidget(options)

        metrics = QHBoxLayout()
        metrics.setSpacing(8)
        self.metric_cards = {
            "pages": MetricCard(_t("wc_metric_pages", "Pages"), "globe"),
            "endpoints": MetricCard(_t("wc_metric_endpoints", "Endpoints"), "code"),
            "secrets": MetricCard(_t("wc_metric_secrets", "Secrets"), "warning"),
            "broken": MetricCard(_t("wc_metric_broken", "Broken / errors"), "close"),
            "external": MetricCard(_t("wc_metric_external", "External domains"), "external"),
        }
        for card in self.metric_cards.values():
            metrics.addWidget(card, 1)
        root.addLayout(metrics)

        status_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setFormat(_t("wc_ready", "Ready"))
        self.progress.setFixedHeight(22)
        status_row.addWidget(self.progress, 1)
        self.summary = QLabel("")
        self.summary.setObjectName("Muted")
        status_row.addWidget(self.summary)
        root.addLayout(status_row)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel(_t("wc_show", "Show") + ":"))
        self.status_filter = QComboBox()
        self.status_filter.addItem(_t("wc_all", "All"), "all")
        self.status_filter.addItem(_t("wc_successful", "Successful"), "success")
        self.status_filter.addItem(_t("wc_broken", "Broken"), "broken")
        self.status_filter.addItem(_t("wc_errors", "Errors"), "error")
        self.status_filter.addItem(_t("wc_scripts", "JavaScript"), "script")
        self.status_filter.addItem(_t("wc_interesting", "With findings"), "findings")
        self.status_filter.addItem(_t("wc_hide_duplicates", "Unique content"), "unique")
        self.status_filter.currentIndexChanged.connect(self.apply_filter)
        filter_row.addWidget(self.status_filter)
        self.result_search = QLineEdit()
        self.result_search.setPlaceholderText(_t("wc_filter_hint", "Filter by URL or title"))
        self.result_search.setClearButtonEnabled(True)
        self.result_search.textChanged.connect(self.apply_filter)
        filter_row.addWidget(self.result_search, 1)
        self.export_button = QPushButton(_t("wc_export", "Export"))
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_report)
        self.graph_button = QPushButton(_t("wc_graph", "Open Graph"))
        self.graph_button.setEnabled(False)
        self.graph_button.clicked.connect(self.open_graph)
        filter_row.addWidget(self.export_button)
        from laitoxx.app.reporting import data_report

        from .report_export import report_button

        filter_row.addWidget(report_button(self, lambda: data_report("web_crawler", self._report.to_dict()) if self._report else None))
        filter_row.addWidget(self.graph_button)
        root.addLayout(filter_row)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        self.result_tabs = QTabWidget()
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(
            [
                _t("wc_col_status", "Status"),
                _t("wc_col_source", "Source"),
                _t("wc_depth", "Depth"),
                "URL",
                _t("wc_col_title", "Title"),
                _t("wc_col_type", "Type"),
                _t("wc_col_size", "Size"),
                _t("wc_col_time", "Time"),
                _t("wc_col_notes", "Notes"),
            ]
        )
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        for column in range(len(self.COLUMNS)):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(self.COLUMNS.index("url"), QHeaderView.ResizeMode.Stretch)
        for name, width in (("status", 70), ("source", 90), ("depth", 60), ("title", 240), ("type", 140), ("size", 80), ("time", 80), ("notes", 220)):
            self.table.setColumnWidth(self.COLUMNS.index(name), width)
        self.table.itemSelectionChanged.connect(self.show_selected_details)
        self.table.itemDoubleClicked.connect(self._copy_table_url)
        self.result_tabs.addTab(self.table, _t("wc_pages_tab", "Pages"))

        self.findings_tree = QTreeWidget()
        self.findings_tree.setHeaderLabels([_t("wc_finding", "Finding"), _t("wc_finding_source", "Where")])
        self.findings_tree.setAlternatingRowColors(True)
        self.findings_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.findings_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.findings_tree.setColumnWidth(1, 320)
        self.findings_tree.itemDoubleClicked.connect(self._copy_tree_value)
        self.result_tabs.addTab(self.findings_tree, _t("wc_findings_tab", "Findings"))

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(
            [
                _t("wc_tree_tab", "Site Tree"),
                _t("wc_col_status", "Status"),
                _t("wc_col_title", "Title"),
            ]
        )
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.result_tabs.addTab(self.tree, _t("wc_tree_tab", "Site Tree"))
        splitter.addWidget(self.result_tabs)

        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(True)
        self.details.setPlaceholderText(
            _t("wc_details_hint", "Select a page to inspect links, forms, assets and headers.")
        )
        splitter.addWidget(self.details)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([480, 260])
        root.addWidget(splitter, 1)
        self._reset_metrics()

    def _config(self) -> CrawlConfig:
        return CrawlConfig(
            seed_url=self.url_input.text().strip(),
            max_pages=self.max_pages.value(),
            max_depth=self.max_depth.value(),
            concurrency=self.concurrency.value(),
            request_delay=self.delay.value(),
            timeout=self.timeout.value(),
            max_response_bytes=self.max_size.value() * 1_000_000,
            scope=self.scope.currentData(),
            query_policy=self.query_policy.currentData(),
            respect_robots=self.robots.isChecked(),
            use_sitemap=self.sitemap.isChecked(),
            analyze_scripts=self.analyze_js.isChecked(),
            max_scripts=self.max_scripts.value() if self.analyze_js.isChecked() else 0,
            follow_script_paths=self.follow_js.isChecked(),
        ).validated()

    def start_crawl(self) -> None:
        if self._thread is not None:
            return
        try:
            config = self._config()
        except ValueError as error:
            QMessageBox.warning(self, _t("wc_title", "Web Crawler"), str(error))
            return
        self._report = None
        self._pages.clear()
        self._started_monotonic = time.monotonic()
        self._queue_count = 0
        self.table.setRowCount(0)
        self.tree.clear()
        self.findings_tree.clear()
        self.details.clear()
        self._reset_metrics()
        self._control = JobControl()
        self._thread = QThread(self)
        self._worker = _CrawlerWorker(config, self._control)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.on_progress)
        self._worker.page.connect(self.on_page)
        self._worker.completed.connect(self.on_completed)
        self._worker.failed.connect(self.on_failed)
        self._worker.completed.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()
        self.progress.setRange(0, 0)
        self.progress.setFormat(_t("wc_starting", "Fetching robots.txt and sitemap"))
        self.start_button.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.stop_button.setEnabled(True)
        self.export_button.setEnabled(False)
        self.graph_button.setEnabled(False)

    def toggle_pause(self) -> None:
        if self._control is None:
            return
        if self._control.paused:
            self._control.resume()
            self.pause_button.setText(_t("wc_pause", "Pause"))
        else:
            self._control.pause()
            self.pause_button.setText(_t("wc_resume", "Resume"))

    def stop_crawl(self) -> None:
        if self._control is not None:
            self._control.cancel()
            self.stop_button.setEnabled(False)
            self.progress.setFormat(_t("wc_stopping", "Stopping"))

    def on_progress(self, event) -> None:
        if event.phase == "complete":
            return
        maximum = max(1, event.total)
        self.progress.setRange(0, maximum)
        self.progress.setValue(min(event.completed, maximum))
        self.progress.setFormat(f"{event.completed}/{event.total}  {event.message}".strip())
        queue_match = re.search(r"Queue:\s*(\d+)", event.message)
        if queue_match:
            self._queue_count = int(queue_match.group(1))
        self._update_summary()

    def on_page(self, page) -> None:
        self._pages.append(page)
        self._append_page(page)
        self._update_summary()

    def _reset_metrics(self) -> None:
        for card in self.metric_cards.values():
            card.value.setText("0")
            card.value.setStyleSheet("")
        self.summary.setText("")

    def _metric(self, key: str, value, tone: str = "") -> None:
        card = self.metric_cards[key]
        card.value.setText(str(value))
        color = self._theme.get(f"{tone}_color") if tone else ""
        card.value.setStyleSheet(f"color: {color};" if color else "")

    def _update_summary(self) -> None:
        pages = [item for item in self._pages if not item.is_script]
        broken = sum(item.broken for item in self._pages)
        errors = sum(bool(item.error) for item in self._pages)
        skipped = sum(item.blocked_by_robots for item in self._pages)
        endpoints = {value for item in self._pages for value in item.endpoints}
        secrets = {(secret["type"], secret["value"]) for item in self._pages for secret in item.secrets}
        external = {
            link.split("/", 3)[2].casefold()
            for item in self._pages
            for link in item.external_links
            if link.startswith(("http://", "https://"))
        }
        self._metric("pages", len(pages))
        self._metric("endpoints", len(endpoints), "accent" if endpoints else "")
        self._metric("secrets", len(secrets), "danger" if secrets else "")
        self._metric("broken", f"{broken} / {errors}", "warning" if broken or errors else "")
        self._metric("external", len(external))
        elapsed = max(0.001, time.monotonic() - self._started_monotonic) if self._started_monotonic else 0
        speed = len(self._pages) / elapsed if elapsed else 0
        parts = [
            f"{_t('wc_queue', 'Queue')}: {self._queue_count}",
            f"JS: {sum(item.is_script for item in self._pages)}",
            f"robots.txt: {skipped}",
            f"{speed:.1f} req/s",
        ]
        self.summary.setText("   ·   ".join(parts))

    def _page_notes(self, page) -> str:
        notes = []
        if page.error:
            notes.append(page.error)
        if page.blocked_by_robots:
            notes.append(_t("wc_note_robots", "Skipped: disallowed by robots.txt"))
        if page.duplicate_of:
            notes.append(_t("wc_note_duplicate", "Same content as") + f" {page.duplicate_of}")
        if page.secrets:
            notes.append(f"{len(page.secrets)} secret(s)")
        if page.endpoints:
            notes.append(f"{len(page.endpoints)} endpoint(s)")
        if page.forms:
            notes.append(f"{len(page.forms)} form(s)")
        if page.redirect_chain and not page.error:
            notes.append(f"→ {page.final_url}")
        return "; ".join(notes)

    def _status_tone(self, page) -> str:
        if page.blocked_by_robots or page.duplicate_of:
            return "text_muted"
        if page.error or page.status is None:
            return "danger"
        if page.status >= 400:
            return "danger" if page.status >= 500 or page.status == 404 else "warning"
        if page.status >= 300:
            return "warning"
        return "success"

    def _append_page(self, page) -> None:
        sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        row = self.table.rowCount()
        self.table.insertRow(row)
        status_text = str(page.status or "") if not page.blocked_by_robots else "robots"
        values = {
            "status": (status_text, page.status if page.status is not None else -1),
            "source": (page.source, None),
            "depth": (str(page.depth), page.depth),
            "url": (page.url, None),
            "title": (page.title, None),
            "type": (page.content_type, None),
            "size": (_size(page.content_length), page.content_length),
            "time": (f"{page.response_ms:.0f} ms" if page.response_ms else "", page.response_ms),
            "notes": (self._page_notes(page), None),
        }
        tone_color = QColor(_hex(self._theme.get(f"{self._status_tone(page)}_color", "#888888")))
        for column, name in enumerate(self.COLUMNS):
            text, sort_value = values[name]
            item = _SortItem(text)
            item.setData(Qt.ItemDataRole.UserRole, page)
            if sort_value is not None:
                item.setData(Qt.ItemDataRole.UserRole + 1, sort_value)
            if name in {"url", "title", "notes"}:
                item.setToolTip(text)
            if name == "status":
                item.setForeground(tone_color)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            elif name == "notes" and page.secrets:
                item.setForeground(QColor(_hex(self._theme["danger_color"])))
            elif page.blocked_by_robots or page.duplicate_of:
                item.setForeground(QColor(_hex(self._theme["text_muted_color"])))
            self.table.setItem(row, column, item)
        self.table.setSortingEnabled(sorting)
        self._apply_filter_row(row)

    def _apply_filter_row(self, row: int) -> None:
        selected = self.status_filter.currentData()
        needle = self.result_search.text().strip().casefold()
        item = self.table.item(row, 0)
        page = item.data(Qt.ItemDataRole.UserRole) if item else None
        visible = page is not None
        if visible:
            if selected == "success":
                visible = page.status is not None and page.status < 400 and not page.error
            elif selected == "broken":
                visible = page.broken
            elif selected == "error":
                visible = bool(page.error)
            elif selected == "script":
                visible = page.is_script
            elif selected == "findings":
                visible = bool(page.secrets or page.endpoints or page.forms or page.emails or page.comments)
            elif selected == "unique":
                visible = not page.duplicate_of and not page.blocked_by_robots
            if needle:
                visible = visible and needle in f"{page.url} {page.title} {page.final_url}".casefold()
        self.table.setRowHidden(row, not visible)

    def apply_filter(self) -> None:
        for row in range(self.table.rowCount()):
            self._apply_filter_row(row)

    def _copy_table_url(self, item) -> None:
        page = item.data(Qt.ItemDataRole.UserRole)
        if page is not None:
            QApplication.clipboard().setText(page.final_url or page.url)
            self.progress.setFormat(_t("wc_copied", "Copied to clipboard"))

    def _copy_tree_value(self, item, _column) -> None:
        if item.childCount() == 0 and item.text(0):
            QApplication.clipboard().setText(item.text(0))
            self.progress.setFormat(_t("wc_copied", "Copied to clipboard"))

    def _c(self, name: str) -> str:
        return _hex(self._theme.get(f"{name}_color", "#888888"))

    def _details_section(self, title: str, items: list[str], limit: int = 60) -> str:
        if not items:
            return ""
        shown = items[:limit]
        more = f"<br><span style='color:{self._c('text_muted')}'>… +{len(items) - limit}</span>" if len(items) > limit else ""
        return (
            f"<p style='margin:10px 0 4px 0; font-weight:700; color:{self._c('accent')};'>{_esc(title)} ({len(items)})</p>"
            f"<div style='margin-left:8px;'>{'<br>'.join(shown)}{more}</div>"
        )

    def _link(self, url: str) -> str:
        return f"<a href='{_esc(url)}' style='color:{self._c('accent')}; text-decoration:none;'>{_esc(url)}</a>"

    def show_selected_details(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        page = items[0].data(Qt.ItemDataRole.UserRole)
        if page is None:
            return
        muted = self._c("text_secondary")
        tone = self._c(self._status_tone(page))
        rows = [
            ("URL", self._link(page.url)),
            (_t("wc_final_url", "Final URL"), self._link(page.final_url) if page.final_url and page.final_url != page.url else ""),
            (_t("wc_col_status", "Status"), f"<b style='color:{tone}'>{_esc(page.status or '-')}</b>"),
            (_t("wc_col_type", "Type"), _esc(page.content_type)),
            (_t("wc_col_size", "Size"), _esc(_size(page.content_length)) + (" (truncated)" if page.truncated else "")),
            (_t("wc_col_title", "Title"), _esc(page.title)),
            (_t("wc_description", "Description"), _esc(page.description)),
            (_t("wc_parent", "Found on"), self._link(page.parent_url) if page.parent_url else ""),
            ("Canonical", self._link(page.canonical_url) if page.canonical_url else ""),
            (_t("wc_technologies", "Technologies"), _esc(", ".join(page.technologies))),
            (_t("wc_col_notes", "Notes"), _esc(self._page_notes(page))),
        ]
        table = "".join(
            f"<tr><td style='color:{muted}; padding:2px 12px 2px 0;' width='130'>{_esc(key)}</td><td>{value}</td></tr>"
            for key, value in rows
            if value
        )
        sections = [f"<table cellspacing='0'>{table}</table>"]
        danger = self._c("danger")
        sections.append(
            self._details_section(
                _t("wc_secrets", "Possible secrets"),
                [
                    f"<b style='color:{danger}'>{_esc(item['type'])}</b>: <code>{_esc(item['value'])}</code>"
                    f"<br><span style='color:{muted}'>{_esc(item.get('context', ''))}</span>"
                    for item in page.secrets
                ],
            )
        )
        sections.append(self._details_section(_t("wc_endpoints", "Endpoints"), [self._link(url) for url in page.endpoints]))
        sections.append(
            self._details_section(_t("wc_external_endpoints", "External APIs"), [self._link(url) for url in page.external_endpoints])
        )
        sections.append(
            self._details_section(
                _t("wc_forms", "Forms"),
                [
                    f"<b>{_esc(form.method)}</b> {self._link(form.action)}"
                    f" <span style='color:{muted}'>[{_esc(', '.join(field.get('name') or field.get('type', '') for field in form.fields))}]</span>"
                    for form in page.forms
                ],
            )
        )
        sections.append(self._details_section("Emails", [_esc(value) for value in page.emails]))
        sections.append(self._details_section(_t("wc_phones", "Phones"), [_esc(value) for value in page.phones]))
        sections.append(self._details_section(_t("wc_comments", "HTML comments"), [_esc(value) for value in page.comments]))
        headers = [f"<span style='color:{self._c('success')}'>+</span> {_esc(name)}" for name in page.security_headers]
        headers += [f"<span style='color:{danger}'>-</span> {_esc(name)}" for name in page.missing_security_headers]
        sections.append(self._details_section(_t("wc_security_headers", "Security headers"), headers))
        sections.append(self._details_section(_t("wc_internal_links", "Internal links"), [self._link(url) for url in page.internal_links], 40))
        sections.append(self._details_section(_t("wc_external_links", "External links"), [self._link(url) for url in page.external_links], 40))
        sections.append(self._details_section(_t("wc_scripts", "JavaScript"), [self._link(url) for url in page.scripts], 30))
        sections.append(self._details_section(_t("wc_redirects", "Redirects"), [self._link(url) for url in page.redirect_chain]))
        self.details.setHtml(f"<div style='color:{self._c('text_primary')}'>{''.join(sections)}</div>")

    def on_completed(self, report) -> None:
        self._report = report
        self.progress.setRange(0, max(1, len(report.pages)))
        self.progress.setValue(len(report.pages))
        state = _t("wc_cancelled", "Cancelled") if report.cancelled else _t("wc_complete", "Complete")
        message = f"{state}: {len(report.pages)} requests in {report.elapsed_seconds:.1f} s"
        if report.issues:
            message += f" · {report.issues[0].message[:80]}"
        skipped = sum(page.blocked_by_robots for page in report.pages)
        if skipped and skipped >= max(1, len(report.pages) - 1):
            message += " · " + _t("wc_robots_blocked_hint", "Most links are disallowed by robots.txt, disable the option to crawl them")
        self.progress.setFormat(message)
        self.start_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.pause_button.setText(_t("wc_pause", "Pause"))
        self.stop_button.setEnabled(False)
        self.export_button.setEnabled(bool(report.pages))
        self.graph_button.setEnabled(bool(report.pages))
        self._update_summary()
        self._build_site_tree(report)
        self._build_findings(report)
        if report.pages and not self.table.selectedItems():
            self.table.selectRow(0)

    def _build_findings(self, report) -> None:
        self.findings_tree.clear()
        findings = report.findings()
        sources: dict[tuple[str, str], str] = {}
        for page in report.pages:
            for attribute in ("emails", "phones", "endpoints", "external_endpoints", "comments"):
                for value in getattr(page, attribute):
                    sources.setdefault((attribute, value), page.url)
        groups = (
            ("secrets", _t("wc_secrets", "Possible secrets"), "danger"),
            ("endpoints", _t("wc_endpoints", "Endpoints"), "accent"),
            ("external_endpoints", _t("wc_external_endpoints", "External APIs"), "accent"),
            ("emails", "Emails", "text_primary"),
            ("phones", _t("wc_phones", "Phones"), "text_primary"),
            ("forms", _t("wc_forms", "Forms"), "text_primary"),
            ("comments", _t("wc_comments", "HTML comments"), "text_secondary"),
            ("robots_rules", "robots.txt", "text_secondary"),
            ("sitemaps", "Sitemaps", "text_secondary"),
            ("technologies", _t("wc_technologies", "Technologies"), "text_primary"),
            ("external_domains", _t("wc_external_domains", "External domains"), "text_primary"),
            ("broken_links", _t("wc_broken", "Broken"), "warning"),
        )
        for key, title, tone in groups:
            values = findings.get(key) or []
            if not values:
                continue
            parent = QTreeWidgetItem([f"{title} ({len(values)})", ""])
            font = parent.font(0)
            font.setBold(True)
            parent.setFont(0, font)
            parent.setForeground(0, QColor(self._c(tone)))
            for value in values[:1000]:
                if key == "secrets":
                    child = QTreeWidgetItem([f"{value['value']}", f"{value['type']} · {value.get('url', '')}"])
                    child.setToolTip(0, value.get("context", ""))
                else:
                    child = QTreeWidgetItem([str(value), sources.get((key, value), "")])
                    child.setToolTip(0, str(value))
                parent.addChild(child)
            self.findings_tree.addTopLevelItem(parent)
            parent.setExpanded(key in {"secrets", "endpoints", "emails"})
        if not self.findings_tree.topLevelItemCount():
            self.findings_tree.addTopLevelItem(QTreeWidgetItem([_t("wc_no_findings", "Nothing interesting found"), ""]))

    def _build_site_tree(self, report) -> None:
        self.tree.clear()
        items: dict[str, QTreeWidgetItem] = {}
        for page in sorted(report.pages, key=lambda item: (item.depth, item.url)):
            if page.is_script:
                continue
            key = page.final_url or page.url
            item = QTreeWidgetItem([key, str(page.status or ""), page.title])
            item.setForeground(1, QColor(self._c(self._status_tone(page))))
            parent = items.get(page.parent_url)
            if parent is None:
                self.tree.addTopLevelItem(item)
            else:
                parent.addChild(item)
            items[key] = item
            items.setdefault(page.url, item)
        self.tree.expandToDepth(1)

    def on_failed(self, message: str) -> None:
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setFormat(f"Error: {message[:100]}")
        self.start_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)

    def _cleanup_thread(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
        if self._thread is not None:
            self._thread.deleteLater()
        self._worker = None
        self._thread = None
        self._control = None

    def export_report(self) -> None:
        if self._report is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            _t("wc_export_title", "Export Crawl Report"),
            "crawl_report.json",
            "JSON (*.json);;CSV (*.csv);;HTML (*.html)",
        )
        if path:
            export_crawl_report(self._report, path)

    def open_graph(self) -> None:
        if self._report is None:
            return
        from laitoxx.features.web_audit.crawler.graph_adapter import build_crawl_graph
        from laitoxx.interfaces.gui.graph_editor import GraphEditorWindow

        if len(self._report.pages) > 300:
            answer = QMessageBox.question(
                self,
                _t("wc_graph", "Open Graph"),
                _t("wc_large_graph", "The report contains more than 300 pages. Open a graph with the first 300 pages?"),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        editor = GraphEditorWindow(self, theme_data=self.theme_data)
        editor._graph = build_crawl_graph(self._report)
        editor._graph_name_edit.setText(editor._graph.name)
        QTimer.singleShot(150, editor._refresh_all)
        editor.exec()

    def update_theme(self, theme_data: dict) -> None:
        self.theme_data = theme_data or {}
        self._theme = resolved_theme(self.theme_data)
        self.setStyleSheet(build_workspace_qss(self.theme_data))
        polish_window(self, self.theme_data)
        if self._pages:
            self.table.setRowCount(0)
            for page in self._pages:
                self._append_page(page)
            if self._report is not None:
                self._build_findings(self._report)
                self._build_site_tree(self._report)

    def closeEvent(self, event) -> None:
        if self._control is not None:
            self._control.cancel()
        if self._thread is not None and self._thread.isRunning():
            stop_and_detach_thread(self._thread, self._worker)
            self._thread = None
            self._worker = None
        super().closeEvent(event)

