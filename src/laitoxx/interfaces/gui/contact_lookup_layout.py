from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTabWidget,
    QVBoxLayout,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.contact_lookup.presentation import status_text

from .contact_lookup_details import ContactDetails
from .leakosint_panel import LeakOsintPanel
from .secondary_windows import MetricCard, WindowHeader
from .vector_icons import icon as vector_icon


class ContactWorkspaceMixin:
    def _build_workspace(self):
        self.setWindowTitle(translator.get("contact_title_" + self.kind))
        width, height = (1180, 1000) if self.kind == "phone" else (1120, 800)
        screen = self.screen().availableGeometry()
        self.resize(min(width, screen.width() - 40), min(height, screen.height() - 60))
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.addWidget(WindowHeader(self.windowTitle(), translator.get("contact_subtitle"),
                                      "phone" if self.kind == "phone" else "mail"))
        controls = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText(translator.get("contact_placeholder_" + self.kind))
        self.input.returnPressed.connect(self.start_search)
        self.start_button = QPushButton(translator.get("contact_search"))
        self.start_button.clicked.connect(self.start_search)
        self.stop_button = QPushButton(translator.get("contact_stop"))
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.cancel_search)
        self.sources_button = QPushButton(translator.get("contact_sources"))
        self.sources_button.clicked.connect(self.choose_sources)
        controls.addWidget(self.input, 1)
        self.leak_toggle = QCheckBox("LeakOSINT")
        self.leak_toggle.setIcon(vector_icon("leak"))
        self.leak_toggle.setToolTip(translator.get("lk_toggle_tip"))
        controls.addWidget(self.leak_toggle)
        self.registration_toggle = QCheckBox(translator.get("contact_registration"))
        self.registration_toggle.setToolTip(translator.get("contact_registration_tip" if self.kind == "email" else "contact_registration_phone_tip"))
        controls.addWidget(self.registration_toggle)
        for button in (self.sources_button, self.start_button, self.stop_button):
            controls.addWidget(button)
        layout.addLayout(controls)
        self.phone_overview = None
        if self.kind == "phone":
            from .phone_overview_panel import PhoneOverviewPanel
            self.phone_overview = PhoneOverviewPanel()
            overview_scroll = QScrollArea()
            overview_scroll.setWidgetResizable(True)
            overview_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            overview_scroll.setMinimumHeight(220)
            overview_scroll.setMaximumHeight(420)
            overview_scroll.setWidget(self.phone_overview)
            layout.addWidget(overview_scroll, 1)
        metrics = QHBoxLayout()
        self.metrics = {}
        for status, icon in (("found", "check"), ("no_data", "search"), ("unchecked", "shield")):
            card = MetricCard(status_text(status), icon)
            self.metrics[status] = card
            metrics.addWidget(card)
        layout.addLayout(metrics)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        layout.addWidget(self.progress)
        self.message = QLabel(translator.get("contact_ready"))
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        toolbar = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.addItem(translator.get("contact_all"), "")
        for status in self.metrics:
            self.filter.addItem(status_text(status), status)
        self.filter.currentIndexChanged.connect(self.apply_filter)
        toolbar.addWidget(self.filter)
        toolbar.addStretch()
        for key, callback in (("open_source", self.open_source), ("copy", self.copy_report), ("export", self.export_report)):
            button = QPushButton(translator.get("contact_" + key))
            button.clicked.connect(callback)
            toolbar.addWidget(button)
        from .report_export import report_button

        toolbar.addWidget(report_button(self, self.build_report))
        layout.addLayout(toolbar)
        splitter = QSplitter()
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([translator.get("contact_source"), translator.get("contact_status"), translator.get("contact_summary")])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self.select_result)
        splitter.addWidget(self.table)
        self.details = ContactDetails()
        tabs = QTabWidget()
        self.tabs = tabs
        tabs.addTab(self.details, translator.get("contact_details"))
        self.leak_panel = LeakOsintPanel(context=self.kind)
        self.leak_panel.report_changed.connect(self._leak_report)
        self.leak_panel.settings_requested.connect(self.open_leakosint_settings)
        self.leak_tab_index = tabs.addTab(self.leak_panel, vector_icon("leak"), "LeakOSINT")
        self.domain_text = QPlainTextEdit()
        self.domain_text.setReadOnly(True)
        if self.kind == "email":
            tabs.addTab(self.domain_text, translator.get("contact_domain"))
        splitter.addWidget(tabs)
        splitter.setSizes([420, 760])
        layout.addWidget(splitter, 1)
        self.refresh_leakosint()
        self.update_theme(self.theme_data)


    def choose_sources(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(translator.get("contact_sources"))
        dialog.resize(440, 580)
        layout = QVBoxLayout(dialog)
        choices = QListWidget()
        for source in self.sources:
            item = QListWidgetItem(source.name, choices)
            item.setData(Qt.ItemDataRole.UserRole, source.id)
            item.setCheckState(Qt.CheckState.Checked if source.id in self.source_ids else Qt.CheckState.Unchecked)
        layout.addWidget(choices)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec():
            self.source_ids = {choices.item(i).data(Qt.ItemDataRole.UserRole) for i in range(choices.count())
                               if choices.item(i).checkState() == Qt.CheckState.Checked}

