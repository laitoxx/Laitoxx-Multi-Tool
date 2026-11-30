from __future__ import annotations

import html
import inspect
import threading
from datetime import UTC, datetime, timedelta, timezone

from PyQt6.QtCore import QDate, QDateTime, QObject, QThread, QTime, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from laitoxx.core.localization.i18n import translator

_JOBS: set = set()


def _t(key: str, **kwargs) -> str:
    return translator.get(key, **kwargs)


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


class FunctionWorker(QThread):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(object)

    def __init__(self, function, *args, **kwargs):
        super().__init__()
        self.function, self.args, self.kwargs = function, args, kwargs
        self.cancel_event = threading.Event()
        parameters = inspect.signature(function).parameters
        if "cancelled" in parameters:
            self.kwargs["cancelled"] = self.cancel_event.is_set
        if "progress" in parameters:
            self.kwargs["progress"] = self.progress.emit
        self.finished.connect(self._release)

    def launch(self):
        _JOBS.add(self)
        self.start()

    def _release(self):
        _JOBS.discard(self)
        self.deleteLater()

    def cancel(self):
        self.cancel_event.set()

    def run(self):
        try:
            result = self.function(*self.args, **self.kwargs)
        except Exception as error:
            if not self.cancel_event.is_set():
                self.failed.emit(str(error)[:400])
            return
        if not self.cancel_event.is_set():
            self.done.emit(result)


class GeoCase(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.path = ""
        self.image = None
        self.context: dict = {}
        self.latitude: float | None = None
        self.longitude: float | None = None
        self.moment: datetime | None = None
        self.hfov = 69.4
        self.vfov = 54.9
        self.authenticity: dict | None = None
        self.zone_hours: int | None = None

    @property
    def has_point(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    @property
    def point(self) -> tuple[float, float] | None:
        return (self.latitude, self.longitude) if self.has_point else None

    def set_point(self, latitude, longitude, *, notify: bool = True) -> None:
        self.latitude, self.longitude = latitude, longitude
        if notify:
            self.changed.emit()

    def load(self, path: str, image, context: dict) -> None:
        self.path, self.image, self.context = path, image, context
        gps = context.get("gps") or {}
        self.latitude, self.longitude = gps.get("latitude"), gps.get("longitude")
        moment = context.get("datetime")
        self.moment = moment if moment is None or moment.tzinfo else moment.replace(tzinfo=UTC)
        fov = context.get("fov") or {}
        self.hfov, self.vfov = fov.get("hfov", 69.4), fov.get("vfov", 54.9)
        self.authenticity = None
        offset = str(context.get("offset") or "")
        self.zone_hours = None
        if len(offset) >= 3 and offset[0] in "+-" and offset[1:3].isdigit():
            self.zone_hours = (1 if offset[0] == "+" else -1) * int(offset[1:3])
        self.changed.emit()


class CaseBar(QFrame):
    pick_requested = pyqtSignal(bool)

    def __init__(self, case: GeoCase, parent=None):
        super().__init__(parent)
        self.case = case
        self.setObjectName("ToolOptions")
        self._updating = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)
        row = QHBoxLayout()
        self.latitude = QLineEdit()
        self.latitude.setPlaceholderText(_t("pg_latitude"))
        self.longitude = QLineEdit()
        self.longitude.setPlaceholderText(_t("pg_longitude"))
        self.pick = QPushButton(_t("pg_pick_on_map"))
        self.pick.setCheckable(True)
        self.pick.toggled.connect(self.pick_requested.emit)
        for widget in (self.latitude, self.longitude):
            widget.editingFinished.connect(self._commit_point)
            row.addWidget(widget, 1)
        row.addWidget(self.pick)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.when = QDateTimeEdit()
        self.when.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.when.setCalendarPopup(True)
        self.zone = QComboBox()
        for hours in range(-12, 15):
            self.zone.addItem(_t("tz_offset_label", offset=f"{hours:+d}"), hours)
        self.zone.setCurrentIndex(self.zone.findData(0))
        self.hfov = QDoubleSpinBox()
        self.hfov.setRange(5, 180)
        self.hfov.setDecimals(1)
        self.hfov.setPrefix(_t("pg_hfov") + " ")
        self.hfov.setSuffix("°")
        self.reset = QPushButton(_t("pg_from_exif"))
        self.reset.clicked.connect(self._reset)
        for widget in (self.when, self.zone):
            row.addWidget(widget)
        self.when.dateTimeChanged.connect(self._commit_time)
        self.zone.currentIndexChanged.connect(self._commit_time)
        self.hfov.valueChanged.connect(self._commit_fov)
        row.addWidget(self.hfov)
        row.addStretch()
        row.addWidget(self.reset)
        layout.addLayout(row)
        self.summary = QLabel()
        self.summary.setObjectName("Muted")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        case.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        self._updating = True
        case = self.case
        self.latitude.setText("" if case.latitude is None else f"{case.latitude:.6f}")
        self.longitude.setText("" if case.longitude is None else f"{case.longitude:.6f}")
        moment = case.moment or datetime.now(UTC).replace(second=0, microsecond=0)
        if case.zone_hours is not None and self.zone.findData(case.zone_hours) >= 0:
            self.zone.setCurrentIndex(self.zone.findData(case.zone_hours))
            case.zone_hours = None
        hours = self.zone.currentData() or 0
        local = moment.astimezone(timezone(timedelta(hours=hours)))
        self.when.setDateTime(QDateTime(QDate(local.year, local.month, local.day), QTime(local.hour, local.minute)))
        self.hfov.setValue(case.hfov)
        parts = []
        context = case.context
        parts.append(_t("pg_source_gps") if context.get("gps") else _t("pg_source_no_gps"))
        if context.get("datetime_text"):
            parts.append(_t("pg_source_time", value=context["datetime_text"] + (" " + context["offset"] if context.get("offset") else "")))
            if not context.get("datetime_has_zone"):
                parts.append(_t("pg_time_zone_unknown"))
        else:
            parts.append(_t("pg_source_no_time"))
        if context.get("camera"):
            parts.append(context["camera"])
        fov = context.get("fov") or {}
        if fov:
            parts.append(_t("pg_source_fov", mm=fov.get("equivalent_mm"), source=fov.get("source")))
        self.summary.setText(" · ".join(parts))
        self._updating = False

    def _commit_point(self) -> None:
        if self._updating:
            return
        try:
            latitude = float(self.latitude.text().replace(",", "."))
            longitude = float(self.longitude.text().replace(",", "."))
        except ValueError:
            return
        if -90 <= latitude <= 90 and -180 <= longitude <= 180:
            self.case.set_point(latitude, longitude)

    def _commit_time(self) -> None:
        if self._updating:
            return
        value = self.when.dateTime()
        date, time = value.date(), value.time()
        local = datetime(date.year(), date.month(), date.day(), time.hour(), time.minute(),
                         tzinfo=timezone(timedelta(hours=self.zone.currentData() or 0)))
        self.case.moment = local.astimezone(UTC)
        self.case.changed.emit()

    def _commit_fov(self, value: float) -> None:
        if self._updating:
            return
        ratio = self.case.vfov / self.case.hfov if self.case.hfov else 0.75
        self.case.hfov, self.case.vfov = value, value * ratio

    def _reset(self) -> None:
        if self.case.path:
            self.case.load(self.case.path, self.case.image, self.case.context)
