from __future__ import annotations

import importlib
import logging
import sys
import threading
import time
from collections.abc import Callable, Sequence

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer
from PyQt6.QtWidgets import QApplication

from laitoxx.interfaces.gui.app_event_filter import install_app_filter, remove_app_filter

INPUT_EVENTS = {
    QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.Wheel,
    QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate,
}


class IdleWarmup(QObject):
    def __init__(self, app: QApplication, modules: Sequence[str], prewarm: Callable[[], None] | None = None,
                 idle_seconds: float = 1.2, prewarm_idle_seconds: float = 2.5):
        super().__init__(app)
        self.app = app
        self.modules = list(modules)
        self.prewarm = prewarm
        self.idle_seconds = idle_seconds
        self.prewarm_idle_seconds = prewarm_idle_seconds
        self.last_input = time.monotonic()
        self.idle = threading.Event()
        self.stopped = threading.Event()
        self.thread: threading.Thread | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self._tick)
        self._switch_interval = sys.getswitchinterval()
        app.aboutToQuit.connect(self.stop)

    def start(self) -> None:
        install_app_filter(self.app, self)
        self.timer.start()
        if self.modules:
            # I shorten the GIL switch interval while imports run so the interface thread regains the interpreter quickly.
            sys.setswitchinterval(0.001)
            self.thread = threading.Thread(target=self._run, name="idle-warmup", daemon=True)
            self.thread.start()

    def stop(self) -> None:
        self.stopped.set()
        self.idle.set()
        self.timer.stop()
        remove_app_filter(self.app, self)
        sys.setswitchinterval(self._switch_interval)

    def eventFilter(self, watched, event):
        if event.type() in INPUT_EVENTS:
            self.last_input = time.monotonic()
            self.idle.clear()
        return False

    def _tick(self) -> None:
        quiet = time.monotonic() - self.last_input
        active = self.app.applicationState() == Qt.ApplicationState.ApplicationActive
        if quiet >= self.idle_seconds or not active:
            self.idle.set()
        else:
            self.idle.clear()
        if self.prewarm is not None and quiet >= self.prewarm_idle_seconds:
            prewarm, self.prewarm = self.prewarm, None
            try:
                prewarm()
            except Exception as error:
                logging.info("Idle prewarm skipped: %s", error)
        if self.prewarm is None and (self.thread is None or not self.thread.is_alive()):
            self.stop()

    def _run(self) -> None:
        for name in self.modules:
            while not self.stopped.is_set() and not self.idle.wait(0.25):
                pass
            if self.stopped.is_set():
                return
            try:
                importlib.import_module(name)
            except Exception as error:
                logging.info("Module warmup skipped %s: %s", name, error)
            time.sleep(0.03)
