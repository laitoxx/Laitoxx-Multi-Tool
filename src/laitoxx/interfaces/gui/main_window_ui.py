from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QSpacerItem,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.interfaces.gui.background_widget import BackgroundWidget
from laitoxx.interfaces.gui.buffered_output import BufferedPlainTextEdit

from .motion import AnimatedButton
from .motion import AnimatedButton as QPushButton
from .vector_icons import icon, set_icon


class GlassButton(AnimatedButton):
    pass


class MainWindowUiMixin:
    def _build_ui(self):
        self.main_container = QWidget()
        self.main_container.setObjectName("WorkspaceRoot")
        self.setCentralWidget(self.main_container)


        self.background_container = BackgroundWidget(self.main_container)
        self._apply_performance_mode()


        self.ui_container = QWidget(self.main_container)
        self.ui_container.setObjectName("UiLayer")
        self.ui_container.setStyleSheet("QWidget#UiLayer { background: transparent; }")

        self._build_topbar()
        self._build_sidebar()
        self._build_main_content()
        self._build_active_tools_panel()

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.sidebar_widget)
        self.splitter.addWidget(self._main_content_widget)
        self.splitter.addWidget(self.active_tools_widget)
        self.splitter.setSizes([245, 1020, 220])

        ui_layout = QVBoxLayout(self.ui_container)
        ui_layout.addWidget(self.topbar_widget)
        ui_layout.addWidget(self.splitter, 1)
        ui_layout.setSpacing(10)
        ui_layout.setContentsMargins(12, 12, 12, 12)

    def _build_topbar(self):
        self.topbar_widget = QWidget()
        self.topbar_widget.setObjectName("TopBar")
        layout = QHBoxLayout(self.topbar_widget)
        layout.setContentsMargins(16, 9, 12, 9)
        from .motion_mark import MotionMark

        self.brand_icon = MotionMark("brand", size=32, box=36)
        layout.addWidget(self.brand_icon)
        brand = QLabel("LAITOXX")
        brand.setObjectName("Brand")
        layout.addWidget(brand)
        layout.addSpacing(18)
        self.search_bar = QLineEdit()
        self.search_icon_action = self.search_bar.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search_bar.setClearButtonEnabled(True)
        self.search_bar.setPlaceholderText(translator.get("search"))
        self.search_bar.textChanged.connect(self._filter_tools)
        layout.addWidget(self.search_bar, 1)
        self.smart_paste_btn = QPushButton(translator.get("Smart Paste"))
        self.smart_paste_btn.setProperty("variant", "primary")
        set_icon(self.smart_paste_btn, "clipboard")
        self.smart_paste_btn.clicked.connect(self._smart_paste)
        layout.addWidget(self.smart_paste_btn)
        self.palette_btn = QPushButton("Ctrl+K")
        set_icon(self.palette_btn, "command")
        self.palette_btn.setProperty("variant", "ghost")
        self.palette_btn.setToolTip(translator.get("Command Palette"))
        self.palette_btn.clicked.connect(self._open_command_palette)
        layout.addWidget(self.palette_btn)

    def _build_sidebar(self):
        self.sidebar_widget = QWidget()
        self.sidebar_widget.setObjectName("Sidebar")
        self.sidebar_widget.setMinimumWidth(240)
        self.sidebar_widget.setMaximumWidth(270)
        layout = QVBoxLayout(self.sidebar_widget)
        layout.setContentsMargins(10, 14, 10, 12)
        layout.setSpacing(5)

        self.nav_title = QLabel()
        self.nav_title.setObjectName("SectionLabel")
        layout.addWidget(self.nav_title)

        self.btn_settings = GlassButton("")
        self.btn_plugin_builder = GlassButton("")
        self.btn_graph_editor = GlassButton("")
        self.btn_create_theme = GlassButton("")

        from PyQt6.QtWidgets import QComboBox

        self.combo_lang = QComboBox()
        self.combo_lang.addItems(["English", "Русский", "Українська", "Türkçe"])

        lang_map = {"en": 0, "ru": 1, "uk": 2, "tr": 3}
        self.combo_lang.setCurrentIndex(lang_map.get(translator.lang, 0))
        self.combo_lang.setStyleSheet("padding: 5px; border-radius: 5px;")

        self.btn_hide_ui = GlassButton("")
        self.btn_exit = GlassButton("")

        for btn, name in (
            (self.btn_settings, "settings"),
            (self.btn_plugin_builder, "plugin"),
            (self.btn_graph_editor, "graph"),
            (self.btn_create_theme, "palette"),
        ):
            set_icon(btn, name)
            btn.setMinimumHeight(38)
            btn.setProperty("nav", True)
            layout.addWidget(btn)
        set_icon(self.btn_hide_ui, "eye")
        set_icon(self.btn_exit, "exit")
        self.btn_hide_ui.setProperty("variant", "ghost")
        self.btn_exit.setProperty("nav", True)
        layout.addWidget(self.btn_hide_ui)
        layout.addWidget(self.combo_lang)
        layout.addSpacerItem(QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
        layout.addWidget(self.btn_exit)

        self.btn_settings.clicked.connect(self._open_settings)
        self.btn_plugin_builder.clicked.connect(self._open_plugin_builder)
        self.btn_graph_editor.clicked.connect(self._open_graph_editor)
        self.btn_create_theme.clicked.connect(self._create_new_theme)
        self.combo_lang.currentIndexChanged.connect(self._on_combo_lang_changed)
        self.btn_hide_ui.clicked.connect(self._toggle_ui_visibility)
        self.btn_exit.clicked.connect(self.close)

    def _build_main_content(self):
        self._main_content_widget = QWidget()
        self._main_content_widget.setObjectName("ContentSurface")
        layout = QVBoxLayout(self._main_content_widget)
        layout.setContentsMargins(18, 16, 18, 14)
        heading = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(4)
        self.workspace_title = QLabel()
        self.workspace_title.setObjectName("PageTitle")
        self.workspace_subtitle = QLabel()
        self.workspace_subtitle.setObjectName("PageSubtitle")
        self.workspace_subtitle.setWordWrap(True)
        titles.addWidget(self.workspace_title)
        titles.addWidget(self.workspace_subtitle)
        heading.addLayout(titles, 1)
        self.tool_count = QLabel()
        self.tool_count.setObjectName("CountBadge")
        heading.addWidget(self.tool_count, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(heading)

        self.stacked_widget = QStackedWidget()
        self.output_area = BufferedPlainTextEdit()


        output_header = QHBoxLayout()
        output_header.setContentsMargins(0, 2, 0, 0)
        output_header.setSpacing(6)
        self.output_title = QLabel()
        self.output_title.setObjectName("SectionLabel")
        output_header.addWidget(self.output_title)
        output_header.addStretch()
        self._btn_add_graph = QPushButton(translator.get("Add results to graph"))
        set_icon(self._btn_add_graph, "graph")
        self._btn_add_graph.setProperty("variant", "ghost")
        self._btn_add_graph.clicked.connect(self._add_output_to_graph)
        output_header.addWidget(self._btn_add_graph)
        self._btn_report = QPushButton(translator.get("report_export"))
        set_icon(self._btn_report, "save")
        self._btn_report.setProperty("variant", "ghost")
        self._btn_report.setToolTip(translator.get("report_export_tip"))
        self._btn_report.clicked.connect(self._export_output_report)
        output_header.addWidget(self._btn_report)
        self._btn_popout = QPushButton(translator.get("terminal"))
        set_icon(self._btn_popout, "external")
        self._btn_popout.setProperty("variant", "ghost")
        self._btn_popout.setToolTip(translator.get("terminal_tooltip"))
        self._btn_popout.setCheckable(True)
        self._btn_popout.clicked.connect(self._toggle_terminal_window)
        output_header.addWidget(self._btn_popout)

        layout.addWidget(self.stacked_widget, 3)
        layout.addLayout(output_header)
        layout.addWidget(self.output_area, 1)

    def _append_output(self, text: str) -> None:
        if not text:
            return
        self.output_area.append_text(text)
        if self._terminal_window and self._terminal_window.isVisible():
            self._terminal_window.append_text(text)

    def _set_output(self, text: str) -> None:
        self.output_area.setPlainText(text or "")
        if self._terminal_window and self._terminal_window.isVisible():
            self._terminal_window.set_text(text or "")

    def _build_active_tools_panel(self):
        self.active_tools_widget = QWidget()
        self.active_tools_widget.setObjectName("ActivityPanel")
        self.active_tools_widget.setMinimumWidth(190)
        self.active_tools_widget.setMaximumWidth(260)
        layout = QVBoxLayout(self.active_tools_widget)
        layout.setContentsMargins(14, 14, 14, 12)
        self.activity_title = QLabel()
        self.activity_title.setObjectName("SectionLabel")
        layout.addWidget(self.activity_title)
        status_row = QHBoxLayout()
        from .motion_mark import MotionMark

        self.activity_icon = MotionMark("activity", size=18, box=20)
        status_row.addWidget(self.activity_icon)
        self.activity_status = QLabel(translator.get("workspace_ready"))
        self.activity_status.setObjectName("StatusDot")
        status_row.addWidget(self.activity_status, 1)
        layout.addLayout(status_row)
        self.activity_hint = QLabel(translator.get("workspace_activity_hint"))
        self.activity_hint.setObjectName("Muted")
        self.activity_hint.setWordWrap(True)
        layout.addWidget(self.activity_hint)
        self.activity_items_layout = layout
        layout.addSpacerItem(QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
