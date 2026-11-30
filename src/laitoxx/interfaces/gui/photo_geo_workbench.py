from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QSplitter, QStackedWidget, QVBoxLayout, QWidget

from .design_system import resolved_theme
from .photo_geo_case import CaseBar, GeoCase, _t
from .photo_geo_pages_auto import AutoPage
from .photo_geo_pages_earth import TidesPage, WeatherPage, WindPage
from .photo_geo_pages_file import AuthenticityPage, JpegOriginPage, StatusBarPage, ThumbnailPage
from .photo_geo_pages_place import NearbyPage, RoutingPage
from .photo_geo_pages_sat import SatellitesPage
from .photo_geo_pages_sky import MoonPage, StarsPage, SunPage
from .photo_geo_pages_terrain import CameraHeightPage, HorizonPage
from .vector_icons import icon

GROUPS = (
    ("pg_group_auto", (AutoPage,)),
    ("pg_group_file", (AuthenticityPage, JpegOriginPage, ThumbnailPage, StatusBarPage)),
    ("pg_group_sky", (SunPage, MoonPage, StarsPage, SatellitesPage)),
    ("pg_group_earth", (WeatherPage, WindPage, TidesPage)),
    ("pg_group_terrain", (HorizonPage, CameraHeightPage)),
    ("pg_group_place", (NearbyPage, RoutingPage)),
)
NEEDS_REAL_PHOTO = {"sun", "moon", "stars", "satellites", "weather", "wind", "tides", "horizon", "height"}


class MethodList(QListWidget):
    method_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIconSize(self.iconSize())
        for group_key, pages in GROUPS:
            header = QListWidgetItem(_t(group_key).upper())
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            self.addItem(header)
            for page in pages:
                item = QListWidgetItem(icon(page.icon), _t(page.title_key))
                item.setData(Qt.ItemDataRole.UserRole, page.key)
                self.addItem(item)
        self.currentItemChanged.connect(self._changed)

    def _changed(self, current, _previous) -> None:
        if current is not None and current.data(Qt.ItemDataRole.UserRole):
            self.method_selected.emit(current.data(Qt.ItemDataRole.UserRole))

    def select(self, key: str) -> None:
        for row in range(self.count()):
            if self.item(row).data(Qt.ItemDataRole.UserRole) == key:
                self.setCurrentRow(row)
                return

    def mark(self, recommended: bool) -> None:
        for row in range(self.count()):
            item = self.item(row)
            key = item.data(Qt.ItemDataRole.UserRole)
            if key in NEEDS_REAL_PHOTO:
                font = item.font()
                font.setItalic(not recommended)
                item.setFont(font)
                item.setToolTip("" if recommended else _t("pg_not_recommended"))


class PhotoGeoWorkbench(QWidget):
    def __init__(self, theme_data: dict | None = None, parent=None):
        super().__init__(parent)
        self.theme_data = dict(theme_data or {})
        self.theme = resolved_theme(self.theme_data)
        self.case = GeoCase()
        self.pick_owner = None
        self.method_list: MethodList | None = None
        self._last_point = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.banner = QLabel(_t("pg_load_hint"))
        self.banner.setWordWrap(True)
        self.banner.setObjectName("Muted")
        layout.addWidget(self.banner)
        self.case_bar = CaseBar(self.case)
        self.case_bar.pick_requested.connect(lambda enabled: self.set_picking(enabled, owner=None))
        layout.addWidget(self.case_bar)
        splitter = QSplitter()
        splitter.setChildrenCollapsible(False)
        self.stack = QStackedWidget()
        splitter.addWidget(self.stack)
        from .location_map_panel import LocationMapPanel

        self.location = LocationMapPanel()
        self.location.setMinimumWidth(360)
        self.map = self.location.map
        self.map.point_picked.connect(self._picked)
        splitter.addWidget(self.location)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([560, 460])
        layout.addWidget(splitter, 1)
        self.pages: dict[str, object] = {}
        for _group, pages in GROUPS:
            for page_class in pages:
                page = page_class(self)
                self.pages[page_class.key] = page
                self.stack.addWidget(page)
        self.case.changed.connect(self._case_changed)
        self.setMinimumHeight(720)
        self.update_theme(self.theme_data)

    def load(self, path: str, image) -> None:
        from laitoxx.features.utilities.photo_intel.exif_info import photo_context

        try:
            context = photo_context(path)
        except Exception:
            context = {}
        self._last_point = None
        self.map.set_overlays([])
        self.map.set_tile_overlay(None)
        self.case.load(path, image, context)
        self.banner.setText(_t("pg_auth_running"))
        current = self.stack.currentWidget()
        if hasattr(current, "activated"):
            current.activated()
        self.pages["auto"].run()

    def show_method(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        page.activated()

    def set_banner(self, text: str, tone: str, *, recommended: bool) -> None:
        self.banner.setText(text)
        self.banner.setStyleSheet(f"color: {self.theme.get(f'{tone}_color', '#888888')}; font-weight: 600;")
        if self.method_list is not None:
            self.method_list.mark(recommended)

    def authenticity_changed(self, result: dict) -> None:
        verdict = result["verdict"]
        names = {"photo": "pg_cat_photo", "ai": "pg_cat_ai", "digital_art": "pg_cat_digital_art", "vector": "pg_cat_vector", "insufficient": "pg_cat_insufficient"}
        model_real = result.get("is_photo", False)
        camera = bool(self.case.context.get("camera"))
        if verdict == "insufficient":
            self.banner.setText(_t("pg_auth_insufficient"))
            self.banner.setStyleSheet(f"color: {self.theme.get('text_secondary_color', '#888888')}; font-weight: 600;")
            if self.method_list is not None:
                self.method_list.mark(camera)
            return
        real = model_real or camera
        key = "pg_banner_real" if model_real else ("pg_banner_conflict" if camera else "pg_banner_not_real")
        color = self.theme["success_color"] if model_real else self.theme["warning_color"]
        self.banner.setText(_t(key, verdict=_t(names[verdict]), confidence=f"{result['confidence'] * 100:.0f}"))
        self.banner.setStyleSheet(f"color: {color}; font-weight: 600;")
        if self.method_list is not None:
            self.method_list.mark(real)

    def bind_list(self, listing: MethodList) -> None:
        self.method_list = listing
        listing.method_selected.connect(self.show_method)
        if self.case.authenticity:
            self.authenticity_changed(self.case.authenticity)

    def set_picking(self, enabled: bool, owner=None) -> None:
        self.pick_owner = owner if enabled else None
        self.map.set_picking(enabled)
        if owner is not None and self.case_bar.pick.isChecked():
            self.case_bar.pick.blockSignals(True)
            self.case_bar.pick.setChecked(False)
            self.case_bar.pick.blockSignals(False)

    def _picked(self, latitude: float, longitude: float) -> None:
        if self.pick_owner is None and self.case_bar.pick.isChecked():
            self.case_bar.pick.setChecked(False)
            self.case.set_point(latitude, longitude)

    def _case_changed(self) -> None:
        point = self.case.point
        if point is None or point == self._last_point:
            return
        self._last_point = point
        label = _t("pg_case_point")
        self.location.show_location(point[0], point[1], label, zoom=16)

    def update_theme(self, theme_data: dict) -> None:
        from .design_system import build_workspace_qss

        self.theme_data = dict(theme_data or {})
        self.theme = resolved_theme(self.theme_data)
        self.setStyleSheet(build_workspace_qss(self.theme_data))
        self.location.update_theme(self.theme_data)

    def shutdown(self) -> None:
        for page in self.pages.values():
            page.cancel()
        self.location.stop()
