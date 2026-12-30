from __future__ import annotations

import logging

from PyQt6.QtCore import QByteArray, QEvent, QObject, QSettings, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QMainWindow, QWidget

from laitoxx.interfaces.gui.app_event_filter import install_app_filter

MIN_WIDTH = 560
MIN_HEIGHT = 380
SCREEN_SHARE = 0.96


def _settings() -> QSettings:
    from laitoxx.core.settings.paths import SETTINGS_DIR

    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    return QSettings(str(SETTINGS_DIR / "window_sizes.ini"), QSettings.Format.IniFormat)


def _managed(widget: QWidget) -> bool:
    if not isinstance(widget, (QDialog, QMainWindow)) or not widget.isWindow():
        return False
    flags = widget.windowFlags()
    if flags & Qt.WindowType.FramelessWindowHint or widget.property("fixedWindowSize"):
        return False
    return widget.windowType() in (Qt.WindowType.Window, Qt.WindowType.Dialog)


def _key(widget: QWidget) -> str:
    return f"{type(widget).__module__}.{type(widget).__name__}"


class WindowSizer(QObject):
    def __init__(self, app: QApplication):
        super().__init__(app)
        self._store = _settings()
        install_app_filter(app, self)

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.Polish and isinstance(watched, QWidget) and not watched.property("_sized") and _managed(watched):
            watched.setProperty("_sized", True)
            self._prepare(watched)
        elif kind == QEvent.Type.Show and isinstance(watched, QWidget) and watched.property("_sized") and not watched.property("_restored"):
            watched.setProperty("_restored", True)
            self._restore(watched)
        elif kind in (QEvent.Type.Hide, QEvent.Type.Close) and isinstance(watched, QWidget) and watched.property("_restored"):
            self._save(watched)
        return False

    def _prepare(self, widget: QWidget) -> None:
        if isinstance(widget, QDialog):
            # I add maximize controls and a size grip so every dialog can follow the screen resolution.
            widget.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint, True)
            widget.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, True)
            widget.setSizeGripEnabled(True)
        widget.setMinimumSize(min(widget.minimumWidth(), MIN_WIDTH), min(widget.minimumHeight(), MIN_HEIGHT))
        widget.setMaximumSize(16777215, 16777215)

    def _restore(self, widget: QWidget) -> None:
        screen = widget.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        saved = self._store.value(_key(widget))
        if isinstance(saved, QByteArray) and not saved.isEmpty():
            try:
                widget.restoreGeometry(saved)
            except Exception:
                logging.info("Saved window size ignored for %s", _key(widget))
        width = min(widget.width(), int(area.width() * SCREEN_SHARE))
        height = min(widget.height(), int(area.height() * SCREEN_SHARE))
        if (width, height) != (widget.width(), widget.height()):
            widget.resize(width, height)
        frame = widget.frameGeometry()
        if not area.contains(frame.topLeft()) or not area.contains(frame.bottomRight()):
            frame.moveCenter(area.center())
            widget.move(max(area.left(), frame.left()), max(area.top(), frame.top()))

    def _save(self, widget: QWidget) -> None:
        if widget.isMinimized():
            return
        self._store.setValue(_key(widget), widget.saveGeometry())


def install_window_sizing(app: QApplication) -> WindowSizer:
    return WindowSizer(app)
