from __future__ import annotations

import re

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.leakosint.config import estimated_price, load_config, word_complexity

from .design_system import build_workspace_qss
from .leakosint_panel import LeakGeocodeWorker, LeakOsintPanel
from .leakosint_web_map import LeakWebMap
from .secondary_windows import WindowHeader, polish_window
from .vector_icons import icon

_DATE = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$")


def _t(key: str, **kwargs) -> str:
    return translator.get(key, **kwargs)


class LeakPersonWindow(QDialog):
    def __init__(self, parent=None, theme_data=None):
        super().__init__(parent)
        self.theme_data = theme_data or {}
        self.geocode_worker = None
        self.setWindowTitle(_t("lk_person_title"))
        self.setWindowFlags(
            self.windowFlags() | Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint
        )
        screen = self.screen().availableGeometry()
        self.resize(min(1320, screen.width() - 40), min(900, screen.height() - 60))
        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.addWidget(WindowHeader(_t("lk_person_title"), _t("lk_person_subtitle"), "user-scan"))

        form = QFrame()
        form.setObjectName("ToolOptions")
        grid = QGridLayout(form)
        grid.setContentsMargins(12, 10, 12, 10)
        grid.setHorizontalSpacing(8)
        self.last_name = QLineEdit()
        self.last_name.setPlaceholderText(_t("lk_person_last"))
        self.first_name = QLineEdit()
        self.first_name.setPlaceholderText(_t("lk_person_first"))
        self.middle_name = QLineEdit()
        self.middle_name.setPlaceholderText(_t("lk_person_middle"))
        self.birth_date = QLineEdit()
        self.birth_date.setPlaceholderText(_t("lk_person_birth"))
        self.birth_date.setMaximumWidth(170)
        for column, widget in enumerate((self.last_name, self.first_name, self.middle_name, self.birth_date)):
            widget.textChanged.connect(self._update_cost)
            widget.returnPressed.connect(self.start_search)
            grid.addWidget(widget, 0, column)
        self.search_button = QPushButton(_t("lk_person_search"))
        self.search_button.setProperty("variant", "primary")
        self.search_button.setIcon(icon("search"))
        self.search_button.clicked.connect(self.start_search)
        grid.addWidget(self.search_button, 0, 4)
        self.cost = QLabel()
        self.cost.setObjectName("Muted")
        grid.addWidget(self.cost, 1, 0, 1, 5)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        root.addWidget(form)

        splitter = QSplitter()
        splitter.setChildrenCollapsible(False)
        self.panel = LeakOsintPanel(context="person")
        self.panel.report_changed.connect(self._report_changed)
        self.panel.settings_requested.connect(self.open_settings)
        splitter.addWidget(self.panel)
        map_host = QWidget()
        map_layout = QVBoxLayout(map_host)
        map_layout.setContentsMargins(0, 0, 0, 0)
        map_title = QLabel(_t("lk_person_map"))
        map_title.setObjectName("SectionLabel")
        map_layout.addWidget(map_title)
        self.map = LeakWebMap()
        map_layout.addWidget(self.map, 1)
        controls = QHBoxLayout()
        self.map_status = QLabel(_t("lk_person_map_hint"))
        self.map_status.setObjectName("Muted")
        self.map_status.setWordWrap(True)
        controls.addWidget(self.map_status, 1)
        fit = QPushButton(_t("phone_fit"))
        fit.clicked.connect(self.map.fit_area)
        controls.addWidget(fit)
        map_layout.addLayout(controls)
        credit = QLabel('© Esri | <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap</a>')
        credit.setOpenExternalLinks(True)
        credit.setObjectName("Muted")
        map_layout.addWidget(credit)
        # I show map attribution inside the map itself, so this label stays hidden.
        credit.hide()
        splitter.addWidget(map_host)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([820, 460])
        root.addWidget(splitter, 1)
        self.layers: list[dict] = []
        self.update_theme(self.theme_data)
        self._update_cost()

    def query(self) -> str:
        parts = [widget.text().strip() for widget in (self.last_name, self.first_name, self.middle_name)]
        name = " ".join(part for part in parts if part)
        date = self.birth_date.text().strip()
        match = _DATE.match(date)
        if match:
            date = f"{int(match.group(1)):02d}.{int(match.group(2)):02d}.{match.group(3)}"
        return f"{name} {date}".strip() if name else ""

    def _update_cost(self) -> None:
        query = self.query()
        config = load_config()
        if not query:
            self.cost.setText(_t("lk_person_cost_hint"))
            return
        left = "?" if config.requests_left is None else config.requests_left
        self.cost.setText(
            _t(
                "lk_person_cost",
                query=query,
                complexity=word_complexity(query),
                price=f"{estimated_price(query, config.limit):.4f}",
                left=left,
            )
        )

    def start_search(self) -> None:
        query = self.query()
        if len(query.split()) < 2:
            self.cost.setText(_t("lk_person_need_two"))
            return
        if self.birth_date.text().strip() and not _DATE.match(self.birth_date.text().strip()):
            self.cost.setText(_t("lk_person_bad_date"))
            return
        self._cancel_geocode()
        self.layers = []
        self.map.set_layers([])
        self.map_status.setText(_t("lk_person_map_hint"))
        self.panel.run(query, push=self.panel.report is not None)

    def _report_changed(self, report) -> None:
        self._cancel_geocode()
        self.layers = []
        self.map.set_layers([])
        self._update_cost()
        if not report.addresses:
            self.map_status.setText(_t("lk_person_map_empty"))
            return
        if not load_config().geocode_addresses:
            self.map_status.setText(_t("lk_person_map_disabled"))
            return
        self.map_status.setText(_t("lk_person_map_loading", count=min(8, len(report.addresses))))
        worker = LeakGeocodeWorker(report.addresses, "", translator.language)
        worker.layer_ready.connect(self._add_layer)
        worker.finished.connect(self._geocode_done)
        self.geocode_worker = worker
        worker.launch()

    def _add_layer(self, layer) -> None:
        point = (layer.get("latitude"), layer.get("longitude"))
        self.layers = [item for item in self.layers if (item.get("latitude"), item.get("longitude")) != point]
        self.layers.append(layer)
        self.map.set_layers(self.layers)

    def _geocode_done(self) -> None:
        if self.sender() is self.geocode_worker:
            self.geocode_worker = None
            self.map_status.setText(_t("lk_person_map_done", count=len(self.layers)))

    def _cancel_geocode(self) -> None:
        if self.geocode_worker is not None:
            self.geocode_worker.cancel()
            self.geocode_worker = None

    def refresh_leakosint(self) -> None:
        self.panel.refresh_configuration()
        self._update_cost()

    def open_settings(self) -> None:
        from .leakosint_settings import LeakOsintSettingsDialog

        LeakOsintSettingsDialog(self, self.theme_data).exec()
        self.refresh_leakosint()

    def update_theme(self, theme) -> None:
        self.theme_data = dict(theme or {})
        self.setStyleSheet(build_workspace_qss(self.theme_data))
        polish_window(self, self.theme_data)
        self.panel.update_theme(self.theme_data)
        self.map.update_theme(self.theme_data)

    def closeEvent(self, event) -> None:
        self.panel.cancel()
        self._cancel_geocode()
        self.map.stop()
        super().closeEvent(event)
