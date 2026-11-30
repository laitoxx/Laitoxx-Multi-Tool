from __future__ import annotations

from datetime import timedelta

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QToolButton,
    QWidget,
)

from laitoxx.features.utilities.photo_intel import nearby

from .flow_layout import FlowLayout
from .photo_geo_case import FunctionWorker, _t, esc
from .photo_geo_page import MethodPage


def _download(url: str) -> bytes:
    from laitoxx.core.settings.network_manager import new_session
    from laitoxx.features.utilities.photo_intel.environment import USER_AGENT

    with new_session() as session:
        session.headers.update({"User-Agent": USER_AGENT})
        response = session.get(url, timeout=20)
    response.raise_for_status()
    return response.content[:3_000_000]


class ThumbButton(QToolButton):
    def __init__(self, item: dict, parent=None):
        super().__init__(parent)
        self.item = item
        self.setFixedSize(150, 150)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setText(f"{item['distance']} m")
        self.setToolTip(f"{item['title']}\n{item.get('description', '')}\n{item.get('taken', '')}".strip())
        self.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(item["url"])))
        self.worker = None

    def load(self) -> None:
        if not self.item.get("thumbnail"):
            return
        worker = FunctionWorker(_download, self.item["thumbnail"])
        worker.done.connect(self._loaded)
        self.worker = worker
        worker.launch()

    def _loaded(self, data: bytes) -> None:
        pixmap = QPixmap()
        if pixmap.loadFromData(data):
            from PyQt6.QtGui import QIcon

            self.setIcon(QIcon(pixmap))
            self.setIconSize(pixmap.size().scaled(140, 115, Qt.AspectRatioMode.KeepAspectRatio))


class NearbyPage(MethodPage):
    key = "nearby"
    title_key = "pg_nearby_title"
    hint_key = "pg_nearby_hint"
    icon = "image"

    def build(self) -> None:
        self.radius = QSpinBox()
        self.radius.setRange(50, 10000)
        self.radius.setValue(1000)
        self.radius.setSingleStep(250)
        self.radius.setSuffix(" m")
        self.form.addRow(_t("pg_radius"), self.radius)
        self.gallery_host = QWidget()
        self.gallery = FlowLayout(self.gallery_host, 6)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.gallery_host)
        scroll.setMinimumHeight(170)
        self.layout().insertWidget(4, scroll, 2)

    def run(self) -> None:
        if not self.need_point():
            return
        language = _t("pg_locale_code")
        radius = self.radius.value()
        point = self.case.point

        def job():
            items, issues = [], []
            for fetch in (lambda: nearby.wikipedia_nearby(*point, radius, language),
                          lambda: nearby.commons_nearby(*point, min(radius, 3000))):
                try:
                    items += fetch()
                except Exception as error:
                    issues.append(str(error)[:160])
            return {"items": items, "issues": issues}

        self.run_job(job, self._done)

    def _done(self, result: dict) -> None:
        self.gallery.clear()
        items = sorted(result["items"], key=lambda item: item["distance"])
        overlays = []
        rows = []
        for item in items:
            color = "#29b6f6" if item["source"] == "wikipedia" else "#ffb300"
            overlays.append({"type": "marker", "center": [item["latitude"], item["longitude"]], "color": color, "radius": 6,
                             "label": esc(item["title"]),
                             "popup": f"<b>{esc(item['title'])}</b><br>{esc(item.get('description', ''))}<br>"
                                      f"<a href='{esc(item['url'])}'>{esc(item['source'])}</a> · {item['distance']} m"})
            if item["source"] == "commons" or item.get("thumbnail"):
                button = ThumbButton(item)
                self.gallery.addWidget(button)
                button.load()
            if item["source"] == "wikipedia":
                rows.append((f"{item['distance']} m", f"<a href='{esc(item['url'])}'>{esc(item['title'])}</a> {esc(item.get('description', ''))}"))
        overlays.append({"type": "circle", "center": list(self.case.point), "radius": self.radius.value(), "color": "#90a4ae",
                         "fill": 0.03, "weight": 1, "dash": "4 6"})
        self.workbench.map.set_overlays(overlays, fit=True)
        commons = sum(item["source"] == "commons" for item in items)
        body = self.section(_t("pg_nearby_wiki", count=len(rows)), rows[:25] or [(_t("pg_none"), "")])
        body += f"<p>{esc(_t('pg_nearby_commons', count=commons))}</p>"
        for issue in result["issues"]:
            body += f"<p style='color:{self.color('warning')}'>{esc(issue)}</p>"
        self.show_html(body)


class RoutingPage(MethodPage):
    key = "routing"
    title_key = "pg_route_title"
    hint_key = "pg_route_hint"
    icon = "transfer"

    def build(self) -> None:
        self.profile = QComboBox()
        for key in ("auto", "pedestrian", "bicycle"):
            self.profile.addItem(_t("pg_route_" + key), key)
        self.minutes = QLineEdit("15, 30")
        self.second = QLineEdit()
        self.second.setPlaceholderText(_t("pg_route_second_hint"))
        self.pick_second = QPushButton(_t("pg_pick_on_map"))
        self.pick_second.setCheckable(True)
        self.pick_second.toggled.connect(self._toggle_pick)
        self.second_time = QDateTimeEdit()
        self.second_time.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.form.addRow(_t("pg_route_profile"), self.profile)
        self.form.addRow(_t("pg_route_minutes"), self.minutes)
        self.form.addRow(_t("pg_route_second"), self.second)
        self.form.addRow("", self.pick_second)
        self.form.addRow(_t("pg_route_second_time"), self.second_time)
        self.compare_button = QPushButton(_t("pg_route_compare"))
        self.compare_button.clicked.connect(self.compare)
        self.actions.insertWidget(1, self.compare_button)
        self.workbench.map.point_picked.connect(self._picked)

    def activated(self) -> None:
        if self.case.moment is not None:
            from datetime import UTC

            from PyQt6.QtCore import QDate, QDateTime, QTime

            later = self.case.moment.astimezone(UTC) + timedelta(hours=1)
            self.second_time.setDateTime(QDateTime(QDate(later.year, later.month, later.day), QTime(later.hour, later.minute)))

    def _toggle_pick(self, enabled: bool) -> None:
        self.workbench.set_picking(enabled, owner=self if enabled else None)

    def _picked(self, latitude: float, longitude: float) -> None:
        if self.pick_second.isChecked() and self.workbench.pick_owner is self:
            self.second.setText(f"{latitude:.6f}, {longitude:.6f}")
            self.pick_second.setChecked(False)

    def run(self) -> None:
        if not self.need_point():
            return
        try:
            minutes = [int(part) for part in self.minutes.text().replace(";", ",").split(",") if part.strip()]
        except ValueError:
            minutes = [15, 30]
        self.run_job(nearby.isochrone, self._isochrone_done, *self.case.point, minutes or [15, 30], self.profile.currentData())

    def _isochrone_done(self, data: dict) -> None:
        palette = ("#66bb6a", "#ffb300", "#ef5350", "#ab47bc")
        overlays = []
        rows = []
        for index, feature in enumerate(sorted(data.get("features", []), key=lambda item: item["properties"].get("contour", 0))):
            minutes = feature["properties"].get("contour")
            overlays.append({"type": "geojson", "data": feature, "color": palette[index % 4], "fill": 0.12, "weight": 2,
                             "label": _t("pg_route_zone", minutes=minutes)})
            rows.append((_t("pg_route_zone", minutes=minutes), self.profile.currentText()))
        overlays.append({"type": "marker", "center": list(self.case.point), "color": "#ffffff", "radius": 6})
        self.workbench.map.set_overlays(overlays, fit=True)
        self.show_html(self.section(_t("pg_route_zones"), rows))

    def compare(self) -> None:
        if not self.need_point() or not self.need_time():
            return
        try:
            latitude, longitude = (float(part) for part in self.second.text().replace(";", ",").split(","))
        except ValueError:
            self.message(_t("pg_route_need_second"), "warning")
            return
        value = self.second_time.dateTime()
        from datetime import UTC, datetime

        second_local = datetime(value.date().year(), value.date().month(), value.date().day(), value.time().hour(),
                                value.time().minute(), tzinfo=UTC)
        available = abs((second_local - self.case.moment).total_seconds()) / 60
        profile = self.profile.currentData()
        self.run_job(nearby.route, lambda route: self._route_done(route, available, (latitude, longitude)),
                     self.case.point, (latitude, longitude), profile)

    def _route_done(self, route: dict, available: float, second: tuple[float, float]) -> None:
        verdict = nearby.feasibility(route, available)
        tone = "success" if verdict["possible"] else "danger"
        text = _t("pg_route_possible" if verdict["possible"] else "pg_route_impossible", needed=verdict["needed_min"],
                  available=verdict["available_min"])
        points = [[lat, lon] for lon, lat in route["geometry"]["coordinates"]]
        self.workbench.map.set_overlays([
            {"type": "polyline", "points": points, "color": "#29b6f6", "weight": 4},
            {"type": "marker", "center": list(self.case.point), "color": "#66bb6a", "label": "A", "permanent": True},
            {"type": "marker", "center": list(second), "color": "#ef5350", "label": "B", "permanent": True},
        ], fit=True)
        body = f"<p style='font-weight:700; color:{self.color(tone)}'>{esc(text)}</p>"
        body += self.section(_t("pg_details"), [
            (_t("pg_route_distance"), f"{route['distance_m'] / 1000:.1f} km"),
            (_t("pg_route_duration"), f"{route['duration_s'] / 60:.0f} min"),
        ])
        self.show_html(body)

