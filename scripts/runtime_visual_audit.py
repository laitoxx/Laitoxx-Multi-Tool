from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QAbstractAnimation, QEvent, QPointF, QSize, QTimer
from PyQt6.QtGui import QEnterEvent, QIcon
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget

from laitoxx.app.bootstrap import StartupController
from laitoxx.app.startup_services import StartupServices, available_updates, install_update
from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.app_settings import settings
from laitoxx.interfaces.gui.motion import AnimatedButton, reveal
from laitoxx.interfaces.gui.startup_window import StartupWindow
from laitoxx.interfaces.gui.vector_icons import PATHS, icon


def wait_for(predicate, timeout=10000):
    deadline = time.monotonic() + timeout / 1000
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(10)
    assert predicate(), "Timed out waiting for the GUI"


def artwork_and_motion(app):
    for name in PATHS:
        pixels = icon(name, "rgba(167,139,250,0.9)").pixmap(QSize(24, 24), 2.0)
        assert pixels.width() == 48 and pixels.devicePixelRatio() == 2.0
        image = pixels.toImage()
        assert any(image.pixelColor(x, y).alpha() for x in range(48) for y in range(48))
    normal = icon("check", "#a78bfa").pixmap(24, 24).toImage()
    disabled = icon("check", "#a78bfa").pixmap(QSize(24, 24), QIcon.Mode.Disabled).toImage()

    def alpha(img):
        return sum(img.pixelColor(x, y).alpha() for x in range(24) for y in range(24))

    assert alpha(disabled) < alpha(normal)

    class Button(AnimatedButton):
        paints = 0

        def paintEvent(self, event):
            self.paints += 1
            super().paintEvent(event)

    button = Button("\u2699 Settings with a long descriptive title")
    button.setProperty("toolCard", True)
    assert button.text() == "Settings with a long descriptive title" and not button.icon().isNull()
    button.resize(180, 40)
    button.show()
    QTest.qWait(50)
    settings.performance_mode = False
    event = QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5))
    app.sendEvent(button, event)
    QTest.qWait(900)
    assert button._motion.state() == QAbstractAnimation.State.Stopped
    frames = button.paints
    QTest.qWait(180)
    assert button.paints == frames, "Idle hover effect keeps repainting"
    app.sendEvent(button, QEvent(QEvent.Type.Leave))
    button.hide()
    assert button._motion.state() == QAbstractAnimation.State.Stopped
    button.show()
    reveal(button)
    QTest.qWait(240)
    assert button.graphicsEffect() is None, "Entrance effect retained after animation"
    reveal(button)
    button.hide()
    assert button.graphicsEffect() is None, "Hidden entrance animation retained"
    settings.performance_mode = True
    button.show()
    app.sendEvent(button, event)
    reveal(button)
    assert button.graphicsEffect() is None and button._hover == 0
    button.close()
    print("PASS vector_hidpi_disabled_and_idle_motion")


def splash_limits():
    splash = StartupWindow()
    splash.show()
    for n in range(200):
        splash.append_log(f"{n} " + "x" * 1000)
    assert splash.logs.document().blockCount() == 80
    assert len(splash.logs.toPlainText()) <= 80 * 601
    splash.report(80, "Loaded tools")
    splash.report(20, "Previous stage")
    assert splash.progress.value() == 80
    cancelled = []
    splash.cancelled.connect(lambda: cancelled.append(True))
    splash.finish()
    assert not cancelled
    print("PASS bounded_logs_monotonic_progress")


def startup_lifecycle(app):
    with (
        patch("laitoxx.core.settings.tos.is_accepted", return_value=True),
        patch.object(StartupServices, "start") as io,
    ):
        controller = StartupController(app)
        progress = []
        controller.splash.progress.valueChanged.connect(progress.append)
        controller.start()
        assert controller.splash.isVisible() and controller.window is None
        wait_for(lambda: controller.exit_code or (controller.window is not None and controller.window.isVisible()))
        assert controller.exit_code == 0
        assert controller.splash is None
        assert progress[-1] == 100
        assert controller.handler not in logging.getLogger().handlers
        io.assert_called_once()
        window = controller.window
        for lang in ("ru", "uk", "tr", "en"):
            translator.set_language(lang)
            window.retranslate_ui()
            assert window.workspace_title.text() == translator.get("workspace_title")
            assert not window.btn_settings.icon().isNull()
            assert "⧉" not in window._btn_popout.text()
        window.close()
        controller.services.stopped.set()

    with (
        patch("laitoxx.core.settings.tos.is_accepted", return_value=True),
        patch("laitoxx.interfaces.gui.main_window.MainWindow", side_effect=RuntimeError("Controlled startup error")),
    ):
        controller = StartupController(app)
        controller.start()
        wait_for(lambda: controller.exit_code == 1)
        assert controller.splash.isVisible()
        assert "Controlled startup error" in controller.splash.logs.toPlainText()
        controller.splash.close()
        assert controller.cancelled

    declined = SimpleNamespace(exec=lambda: 0, agreed=False)
    with (
        patch("laitoxx.core.settings.tos.is_accepted", return_value=False),
        patch("laitoxx.interfaces.gui.dialogs.UserAgreementDialog", return_value=declined),
        patch("laitoxx.interfaces.gui.main_window.MainWindow") as window_factory,
    ):
        controller = StartupController(app)
        controller.start()
        wait_for(lambda: controller.cancelled)
        window_factory.assert_not_called()
        assert controller.handler not in logging.getLogger().handlers

    controller = StartupController(app)
    controller.start()
    controller.splash.close()
    QTest.qWait(50)
    assert controller.window is None and controller.cancelled
    print("PASS startup_success_error_decline_cancel_and_retranslation")


def background_checks():
    host = QWidget()
    service = StartupServices(host)
    release = threading.Event()
    finished = [threading.Event(), threading.Event()]

    def work(index):
        release.wait(10)
        finished[index].set()

    with (
        patch.object(service, "_check_updates", lambda: work(0)),
        patch.object(service, "_check_network", lambda: work(1)),
    ):
        service.start()
        ticks = []
        timer = QTimer()
        timer.timeout.connect(lambda: ticks.append(True))
        timer.start(10)
        # I require ticks while both checks are still pending instead of a tick rate, which depends on the machine load.
        wait_for(lambda: len(ticks) >= 3, timeout=5000)
        timer.stop()
        assert not any(event.is_set() for event in finished), "Startup I/O blocks the event loop"
        release.set()
        assert all(event.wait(5) for event in finished)
    service.stopped.set()
    host.close()

    def result(output="", code=0):
        return subprocess.CompletedProcess([], code, output, "")

    with patch("laitoxx.app.startup_services.git", side_effect=[result(), result(), result(), result("3")]):
        assert available_updates() == 3
    with patch("laitoxx.app.startup_services.git", return_value=result(" M start.py")) as git:
        assert install_update() is False
        assert git.call_count == 1, "Dirty workspace must not be updated"
    with patch("laitoxx.app.startup_services.git", side_effect=[result(), result()]) as git:
        assert install_update()
        assert git.call_args.args == ("pull", "--ff-only")
    print("PASS responsive_background_checks_and_guarded_update")


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    settings.open_website_on_startup = False
    settings.language = "en"
    translator.set_language("en")
    artwork_and_motion(app)
    splash_limits()
    startup_lifecycle(app)
    background_checks()
    print("PASS visual_refresh_audit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
