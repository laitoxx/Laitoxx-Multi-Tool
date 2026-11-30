# ruff: noqa: F405

from .network_info_window_context import *  # noqa: F403
from .network_info_window_part1 import NetworkInfoWindowMixin1
from .network_info_window_part2 import NetworkInfoWindowMixin2
from .network_info_window_part3 import NetworkInfoWindowMixin3


class NetworkInfoWindow(NetworkInfoWindowMixin1, NetworkInfoWindowMixin2, NetworkInfoWindowMixin3, QDialog):
    osint_data_ready = pyqtSignal(dict)
    subdomain_progress = pyqtSignal(object)
    subdomain_ready = pyqtSignal(object)
    subdomain_failed = pyqtSignal(str)
    domain_report_ready = pyqtSignal(dict)

    def __init__(self, parent=None, mode="ip", theme_data=None):
        super().__init__(parent)
        self.mode = mode
        self.theme_data = theme_data or {}
        if mode == "ip":
            self.setWindowTitle(translator.get("ni_title_ip"))
        elif mode == "mac":
            self.setWindowTitle(translator.get("ni_title_mac"))
        else:
            self.setWindowTitle(translator.get("ni_title_website"))
        self.resize(1100, 750)
        self.setWindowOpacity(0.92)
        self._search_task = None
        self._osint_cancel = threading.Event()
        self._closed = False
        self.finished.connect(self._cancel_background)
        self.osint_data_ready.connect(self._on_osint_data_ready)
        self.subdomain_progress.connect(self._on_subdomain_progress)
        self.subdomain_ready.connect(self._on_subdomain_ready)
        self.subdomain_failed.connect(self._on_subdomain_failed)
        self.domain_report_ready.connect(self._on_domain_report)
        self._domain_report = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        self.header = None
        if mode == "website":
            from .secondary_windows import WindowHeader

            self.header = WindowHeader(
                translator.get("ni_title_website"),
                translator.get("di_header_hint"),
                "domain",
            )
            layout.addWidget(self.header)

        top_bar = QHBoxLayout()
        self.input_field = QLineEdit()
        if mode == "ip":
            self.input_field.setPlaceholderText(translator.get("ni_placeholder_ip"))
        elif mode == "mac":
            self.input_field.setPlaceholderText(translator.get("ni_placeholder_mac"))
        else:
            self.input_field.setPlaceholderText(translator.get("ni_placeholder_domain"))
        self.input_field.returnPressed.connect(self.run_search)

        self.search_btn = QPushButton(translator.get("ni_search"))
        self.search_btn.clicked.connect(self.run_search)

        top_bar.addWidget(self.input_field)
        top_bar.addWidget(self.search_btn)
        from .report_export import report_button

        self.report_btn = report_button(self, self._build_report)
        top_bar.addWidget(self.report_btn)
        if self.mode == "website":
            self.subdomain_btn = QPushButton(translator.get("di_discover_subdomains"))
            self.subdomain_btn.setToolTip(translator.get("di_subdomain_hint"))
            self.subdomain_btn.clicked.connect(self._run_subdomain_discovery)
            top_bar.addWidget(self.subdomain_btn)
        layout.addLayout(top_bar)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)


        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, 1)


        self.tabs = QTabWidget()
        self.overview = None
        if self.mode == "website":
            from .domain_intelligence_view import DomainOverview

            self.overview_tab = QWidget()
            overview_layout = QVBoxLayout(self.overview_tab)
            overview_layout.setContentsMargins(10, 10, 10, 10)
            self.overview = DomainOverview()
            overview_layout.addWidget(self.overview)
            actions = QHBoxLayout()
            actions.addStretch()
            self.copy_report_btn = QPushButton(translator.get("di_copy_json"))
            self.copy_report_btn.setEnabled(False)
            self.copy_report_btn.clicked.connect(self._copy_domain_report)
            self.export_report_btn = QPushButton(translator.get("di_export"))
            self.export_report_btn.setEnabled(False)
            self.export_report_btn.clicked.connect(self._export_domain_report)
            actions.addWidget(self.copy_report_btn)
            actions.addWidget(self.export_report_btn)
            overview_layout.addLayout(actions)
            self.tabs.addTab(self.overview_tab, translator.get("di_overview"))
        self.console_tab = QWidget()
        console_layout = QVBoxLayout(self.console_tab)
        console_layout.setContentsMargins(0, 0, 0, 0)
        self.console_output = QTextEdit()
        self.console_output.setReadOnly(True)
        console_layout.addWidget(self.console_output)
        self.tabs.addTab(
            self.console_tab, translator.get("di_raw_json") if self.mode == "website" else translator.get("ni_terminal")
        )

        if self.mode == "website":
            self.subdomain_tab = QWidget()
            subdomain_layout = QVBoxLayout(self.subdomain_tab)
            subdomain_layout.setContentsMargins(0, 0, 0, 0)
            options = QHBoxLayout()
            self.subdomain_resolve = QCheckBox(translator.get("di_resolve_dns"))
            self.subdomain_resolve.setChecked(True)
            self.subdomain_http = QCheckBox(translator.get("di_probe_http"))
            self.subdomain_filter = QComboBox()
            self.subdomain_filter.addItem(translator.get("di_filter_all"), "all")
            self.subdomain_filter.addItem(translator.get("di_filter_resolved"), "resolved")
            self.subdomain_filter.addItem(translator.get("di_filter_http"), "http")
            self.subdomain_filter.addItem(translator.get("di_filter_wildcard"), "wildcard")
            self.subdomain_filter.currentIndexChanged.connect(self._filter_subdomains)
            self.subdomain_stop_btn = QPushButton(translator.get("di_stop"))
            self.subdomain_stop_btn.setEnabled(False)
            self.subdomain_stop_btn.clicked.connect(self._stop_subdomain_discovery)
            self.subdomain_export_btn = QPushButton(translator.get("di_export"))
            self.subdomain_export_btn.setEnabled(False)
            self.subdomain_export_btn.clicked.connect(self._export_subdomains)
            self.subdomain_graph_btn = QPushButton(translator.get("di_open_graph"))
            self.subdomain_graph_btn.setEnabled(False)
            self.subdomain_graph_btn.clicked.connect(self._open_subdomain_graph)
            for widget in (
                self.subdomain_resolve,
                self.subdomain_http,
                self.subdomain_filter,
                self.subdomain_stop_btn,
                self.subdomain_export_btn,
                self.subdomain_graph_btn,
            ):
                options.addWidget(widget)
            options.addStretch()
            subdomain_layout.addLayout(options)
            self.subdomain_progress_bar = QProgressBar()
            self.subdomain_progress_bar.setFormat(translator.get("di_ready"))
            subdomain_layout.addWidget(self.subdomain_progress_bar)
            self.subdomain_table = QTableWidget(0, 7)
            self.subdomain_table.setHorizontalHeaderLabels(
                [
                    translator.get("di_col_hostname"),
                    translator.get("di_col_dns"),
                    "IPv4",
                    "IPv6",
                    "CNAME",
                    "HTTP",
                    translator.get("di_col_source"),
                ]
            )
            self.subdomain_table.setSortingEnabled(True)
            subdomain_layout.addWidget(self.subdomain_table)
            self.tabs.addTab(self.subdomain_tab, translator.get("di_subdomains"))

        splitter.addWidget(self.tabs)


        self.location = None
        self.map_view = None
        if self.mode in ("ip", "mac"):
            from .location_map_panel import LocationMapPanel

            self.location = LocationMapPanel()
            splitter.addWidget(self.location)
            splitter.setSizes([550, 550])
        else:
            splitter.setSizes([1100])

        self._worker_thread = None
        self._worker = None
        self._subdomain_control = None
        self._subdomain_report = None
        self.lat = 0.0
        self.lon = 0.0

        self._apply_theme()
