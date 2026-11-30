from __future__ import annotations

import threading

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from laitoxx.core.localization.i18n import translator

from .leakosint_web_map import AreaMap

_JOBS = set()


class AreaContextWorker(QThread):
    context_ready = pyqtSignal(dict)
    area_ready = pyqtSignal(list, float, float, int)
    area_failed = pyqtSignal(str)

    def __init__(self, latitude, longitude, *, radius=200, language="en", country_code="", timezone="",
                 with_context=True, with_area=True):
        super().__init__()
        self.latitude, self.longitude, self.radius = float(latitude), float(longitude), int(radius)
        self.language, self.country_code, self.timezone = language, country_code, timezone
        self.with_context, self.with_area = with_context, with_area
        self.cancel_event = threading.Event()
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
        if self.with_context:
            from laitoxx.features.utilities.geo.context import place_context

            try:
                context = place_context(self.latitude, self.longitude, language=self.language,
                                        country_code=self.country_code, timezone=self.timezone)
                if not self.cancel_event.is_set():
                    self.context_ready.emit(context)
            except Exception as error:
                if not self.cancel_event.is_set():
                    self.context_ready.emit({"issues": [str(error)[:160]]})
        if self.with_area and not self.cancel_event.is_set():
            from laitoxx.features.utilities.geo.area import nearby_features

            try:
                features = nearby_features(self.latitude, self.longitude, self.radius, cancelled=self.cancel_event.is_set)
            except Exception as error:
                if not self.cancel_event.is_set():
                    self.area_failed.emit(str(error)[:200])
                return
            if not self.cancel_event.is_set():
                self.area_ready.emit(features, self.latitude, self.longitude, self.radius)


class LocationMapPanel(QWidget):
    context_ready = pyqtSignal(dict)

    def __init__(self, parent=None, *, show_controls: bool = True):
        super().__init__(parent)
        self.worker: AreaContextWorker | None = None
        self.location: dict | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.map = AreaMap()
        self.map.placeholder_key = "geo_map_waiting"
        layout.addWidget(self.map, 1)
        controls = QHBoxLayout()
        self.status = QLabel(translator.get("geo_map_waiting"))
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        controls.addWidget(self.status, 1)
        self.radius = QComboBox()
        for meters in (100, 200, 400, 800):
            self.radius.addItem(translator.get("geo_radius", radius=meters), meters)
        self.radius.setCurrentIndex(1)
        self.radius.currentIndexChanged.connect(self._reload_area)
        self.fit_button = QPushButton(translator.get("phone_fit"))
        self.fit_button.clicked.connect(self.map.fit_area)
        controls.addWidget(self.radius)
        controls.addWidget(self.fit_button)
        self.controls = QWidget()
        self.controls.setLayout(controls)
        self.controls.setVisible(show_controls)
        layout.addWidget(self.controls)
        credit = QLabel('© Esri | <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap</a>'
                        ' | <a href="https://open-meteo.com/">Open-Meteo</a>')
        credit.setOpenExternalLinks(True)
        credit.setObjectName("Muted")
        layout.addWidget(credit)
        # I show map attribution inside the map itself, so this label stays hidden.
        credit.hide()

    def show_location(self, latitude, longitude, label="", *, details="", country_code="", timezone="", zoom=17,
                      with_context=True):
        self.location = {"latitude": float(latitude), "longitude": float(longitude), "label": label, "details": details,
                         "country_code": country_code, "timezone": timezone, "with_context": with_context}
        self.map.clear_area()
        self.map.set_info(None)
        self.map.set_focus(latitude, longitude, label, details=details, zoom=zoom)
        self._start(with_context=with_context)

    def _start(self, *, with_context: bool):
        self.cancel()
        if self.location is None:
            return
        item = self.location
        self.status.setText(translator.get("geo_loading_area"))
        worker = AreaContextWorker(
            item["latitude"], item["longitude"], radius=self.radius.currentData(), language=translator.language,
            country_code=item["country_code"], timezone=item["timezone"], with_context=with_context,
        )
        worker.context_ready.connect(self._on_context)
        worker.area_ready.connect(self._on_area)
        worker.area_failed.connect(self._on_failed)
        self.worker = worker
        worker.launch()

    def _reload_area(self):
        if self.location is not None:
            self._start(with_context=False)

    def _on_context(self, context):
        if self.sender() is not self.worker:
            return
        self.map.set_info(context)
        self.context_ready.emit(context)

    def _on_area(self, features, latitude, longitude, radius):
        if self.sender() is not self.worker:
            return
        self.map.set_area(features, center=(latitude, longitude), radius=radius)
        from laitoxx.features.utilities.geo.area import summarize

        counts = summarize(features)
        if counts:
            parts = [f"{translator.get('geo_cat_' + key)}: {value}" for key, value in counts.items()]
            self.status.setText(translator.get("geo_area_done", radius=radius) + " " + ", ".join(parts))
        else:
            self.status.setText(translator.get("geo_area_empty", radius=radius))

    def _on_failed(self, message):
        if self.sender() is not self.worker:
            return
        self.status.setText(translator.get("geo_area_failed", message=message))

    def set_pins(self, layers, *, fit=False):
        self.map.set_layers(layers, fit=fit)

    def cancel(self):
        if self.worker is not None:
            self.worker.cancel()
            self.worker = None

    def update_theme(self, theme):
        self.map.update_theme(theme)

    def stop(self):
        self.cancel()
        self.map.stop()
