from __future__ import annotations

import threading

from PyQt6.QtCore import QThread, pyqtSignal

from laitoxx.features.osint.leakosint import LeakOsintError, leakosint_search

_JOBS = set()


class LeakOsintWorker(QThread):
    ready = pyqtSignal(object)
    failed = pyqtSignal(str, str)

    def __init__(self, query: str):
        super().__init__()
        self.query = query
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
        try:
            report = leakosint_search(self.query, cancelled=self.cancel_event.is_set)
        except LeakOsintError as error:
            if not self.cancel_event.is_set():
                self.failed.emit(error.code, str(error))
            return
        except Exception as error:
            if not self.cancel_event.is_set():
                self.failed.emit("unexpected", str(error))
            return
        if not self.cancel_event.is_set():
            self.ready.emit(report)


class LeakGeocodeWorker(QThread):
    layer_ready = pyqtSignal(dict)

    def __init__(self, addresses, country_code: str = "", language: str = "ru", limit: int = 8):
        super().__init__()
        self.addresses = list(addresses)
        self.country_code = country_code
        self.language = language
        self.limit = limit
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
        from laitoxx.features.osint.leakosint.geocode import geocode_addresses

        try:
            geocode_addresses(
                self.addresses,
                country_code=self.country_code,
                language=self.language,
                cancelled=self.cancel_event.is_set,
                limit=self.limit,
                on_layer=lambda layer: None if self.cancel_event.is_set() else self.layer_ready.emit(layer),
            )
        except Exception:
            return
