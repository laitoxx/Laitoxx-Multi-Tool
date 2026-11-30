from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QDoubleSpinBox, QGridLayout, QPushButton, QSlider, QSpinBox, QWidget

from laitoxx.features.utilities.photo_intel import horizon, optics

from .photo_geo_case import _t, esc
from .photo_geo_page import MethodPage


class PhotoOverlay(QWidget):
    clicked = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap: QPixmap | None = None
        self.profile: dict | None = None
        self.heading = 0.0
        self.pitch = 0.0
        self.hfov = 69.4
        self.vfov = 54.9
        self.opacity = 0.8
        self.row: float | None = None
        self.color = QColor("#ff3d71")
        self.setMinimumHeight(260)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_image(self, image) -> None:
        from ._image_workers import pil_to_qpixmap

        self.pixmap = pil_to_qpixmap(image) if image is not None else None
        self.update()

    def _target(self) -> QRectF:
        if not self.pixmap:
            return QRectF(self.rect())
        size = self.pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        target = self._target()
        if self.pixmap:
            painter.drawPixmap(target, self.pixmap, QRectF(self.pixmap.rect()))
        cx, cy = target.center().x(), target.center().y()
        half_w, half_h = target.width() / 2, target.height() / 2
        tan_h, tan_v = math.tan(math.radians(self.hfov / 2)), math.tan(math.radians(self.vfov / 2))
        if self.profile:
            path = QPainterPath()
            started = False
            for azimuth, angle in zip(self.profile["azimuths"], self.profile["angles"], strict=True):
                relative = (azimuth - self.heading + 540) % 360 - 180
                if abs(relative) >= 89:
                    started = False
                    continue
                x = cx + math.tan(math.radians(relative)) / tan_h * half_w
                y = cy - math.tan(math.radians(angle - self.pitch)) / tan_v * half_h
                point = QPointF(x, y)
                if not started:
                    path.moveTo(point)
                    started = True
                else:
                    path.lineTo(point)
            color = QColor(self.color)
            color.setAlphaF(self.opacity)
            painter.setPen(QPen(color, 2.5))
            painter.drawPath(path)
        if self.row is not None:
            y = target.top() + self.row * target.height()
            painter.setPen(QPen(QColor("#ffb300"), 2, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(target.left(), y), QPointF(target.right(), y))
        painter.setPen(QPen(QColor(255, 255, 255, 60), 1, Qt.PenStyle.DotLine))
        painter.drawLine(QPointF(target.left(), cy), QPointF(target.right(), cy))
        painter.end()

    def mousePressEvent(self, event) -> None:
        target = self._target()
        if target.contains(event.position()):
            self.row = (event.position().y() - target.top()) / target.height()
            self.update()
            self.clicked.emit(self.row)


def _slider(minimum: int, maximum: int, value: int) -> QSlider:
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(minimum, maximum)
    slider.setValue(value)
    return slider


class HorizonPage(MethodPage):
    key = "horizon"
    title_key = "pg_horizon_title"
    hint_key = "pg_horizon_hint"
    icon = "layers"

    def build(self) -> None:
        self.overlay = PhotoOverlay()
        self.layout().insertWidget(3, self.overlay, 3)
        self.heading = _slider(0, 359, 0)
        self.pitch = _slider(-300, 300, 0)
        self.opacity = _slider(10, 100, 80)
        self.distance = QSpinBox()
        self.distance.setRange(5, 80)
        self.distance.setValue(30)
        self.distance.setSuffix(" km")
        self.step = QSpinBox()
        self.step.setRange(20, 5000)
        self.step.setValue(200)
        self.step.setSuffix(" m")
        for slider in (self.heading, self.pitch, self.opacity):
            slider.valueChanged.connect(self._redraw)
        self.form.addRow(_t("pg_horizon_heading"), self.heading)
        self.form.addRow(_t("pg_horizon_pitch"), self.pitch)
        self.form.addRow(_t("pg_horizon_opacity"), self.opacity)
        self.form.addRow(_t("pg_horizon_distance"), self.distance)
        moves = QGridLayout()
        for label, row, column, bearing in (("↑", 0, 1, 0), ("←", 1, 0, 270), ("→", 1, 2, 90), ("↓", 2, 1, 180)):
            button = QPushButton(label)
            button.setFixedWidth(40)
            button.clicked.connect(lambda _=False, b=bearing: self._move(b))
            moves.addWidget(button, row, column)
        moves.addWidget(self.step, 1, 1)
        holder = QWidget()
        holder.setLayout(moves)
        self.form.addRow(_t("pg_horizon_move"), holder)

    def activated(self) -> None:
        self.overlay.set_image(self.case.image)
        self.overlay.hfov, self.overlay.vfov = self.case.hfov, self.case.vfov
        self._redraw()

    def _redraw(self) -> None:
        self.overlay.heading = float(self.heading.value())
        self.overlay.pitch = self.pitch.value() / 10
        self.overlay.opacity = self.opacity.value() / 100
        self.overlay.hfov, self.overlay.vfov = self.case.hfov, self.case.vfov
        profile = self.overlay.profile
        if profile:
            center = profile["center"]
            if abs((self.heading.value() - center + 540) % 360 - 180) > profile["span"] / 2 - self.case.hfov / 2:
                self.message(_t("pg_horizon_out_of_range"), "warning")
        self.overlay.update()

    def _move(self, bearing: float) -> None:
        if not self.case.has_point:
            return
        latitude, longitude = horizon.destination(*self.case.point, bearing, self.step.value())
        self.case.set_point(latitude, longitude)
        self.run()

    def run(self) -> None:
        if not self.need_point():
            return
        heading = float(self.heading.value())
        span = min(360.0, max(self.case.hfov * 1.8, 90.0))
        self.run_job(horizon.horizon_profile, self._done, *self.case.point, heading, span, max_km=self.distance.value(),
                     busy_key="pg_horizon_loading")

    def _done(self, profile: dict) -> None:
        profile["center"] = float(self.heading.value())
        profile["span"] = min(360.0, max(self.case.hfov * 1.8, 90.0))
        self.overlay.profile = profile
        self._redraw()
        peak = max(profile["angles"])
        self.show_html(self.section(_t("pg_horizon_result"), [
            (_t("pg_horizon_ground"), f"{profile['ground']:.0f} m"),
            (_t("pg_horizon_peak"), f"{peak:.1f}°"),
            (_t("pg_horizon_dataset"), esc(profile["dataset"])),
        ]))
        self.workbench.map.set_overlays([
            {"type": "polyline", "points": [list(self.case.point), list(horizon.destination(*self.case.point, profile["center"],
                                                                                        self.distance.value() * 1000))],
             "color": "#ff3d71", "weight": 2, "dash": "6 6", "label": _t("pg_horizon_heading")},
        ])


class CameraHeightPage(MethodPage):
    key = "height"
    title_key = "pg_height_title"
    hint_key = "pg_height_hint"
    icon = "layers"

    def build(self) -> None:
        self.overlay = PhotoOverlay()
        self.overlay.clicked.connect(lambda _row: self.run())
        self.layout().insertWidget(3, self.overlay, 3)
        self.pitch = QDoubleSpinBox()
        self.pitch.setRange(-20, 20)
        self.pitch.setDecimals(1)
        self.pitch.setSuffix("°")
        self.pitch.valueChanged.connect(lambda _value: self.run())
        self.form.addRow(_t("pg_horizon_pitch"), self.pitch)

    def activated(self) -> None:
        self.overlay.set_image(self.case.image)

    def run(self) -> None:
        if self.overlay.row is None or self.case.image is None:
            self.message(_t("pg_height_click"), "text_secondary")
            return
        height_px = self.case.image.height
        result = optics.camera_height(self.overlay.row * height_px, height_px, self.case.vfov, self.pitch.value())
        if not result["valid"]:
            self.message(_t("pg_height_above_center"), "warning")
            return
        low, high = result["range_m"]
        self.show_html(self.section(_t("pg_height_result"), [
            (_t("pg_height_dip"), f"{result['dip']:.2f}°"),
            (_t("pg_height_height"), f"{result['height_m']:.1f} m ({low:.1f} … {high:.1f} m)"),
            (_t("pg_height_floors"), f"≈ {result['floors']:.0f}"),
            (_t("pg_height_horizon_distance"), f"{optics.horizon_distance_km(result['height_m']):.1f} km"),
            (_t("pg_vfov"), f"{self.case.vfov:.1f}°"),
        ]))
