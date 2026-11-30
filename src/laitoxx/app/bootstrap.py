from __future__ import annotations

import datetime
import logging
import sys
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QEventLoop, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication

try:
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    from PyQt6 import QtWebEngineWidgets  # noqa: F401

    from laitoxx.interfaces.gui.managed_web_map import register_map_schemes
    register_map_schemes()
except ImportError:
    pass


WARM_MODULES = (
    "laitoxx.interfaces.gui.network_info_window",
    "laitoxx.interfaces.gui.contact_lookup_window",
    "laitoxx.features.osint.contact_lookup.service",
    "laitoxx.features.osint.contact_lookup.phone_metadata",
    "laitoxx.interfaces.gui.leakosint_person_window",
    "laitoxx.interfaces.gui.web_crawler_window",
    "laitoxx.interfaces.gui.graph_editor",
    "laitoxx.interfaces.gui.tongue_window",
    "laitoxx.interfaces.gui.advanced_web_scanner_window",
    "laitoxx.interfaces.gui.username_osint_window",
    "laitoxx.interfaces.gui.steganography_window",
    "laitoxx.interfaces.gui.image_search_window",
    "laitoxx.interfaces.gui.minecraft_window",
    "laitoxx.features.web_audit.domain_intelligence",
)


def configure_logging() -> Path:
    from laitoxx.core.settings.paths import LOGS_DIR

    log_dir = Path(LOGS_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"gui_{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}.log"
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logging.getLogger().setLevel(logging.INFO)
    logging.getLogger().addHandler(handler)
    return log_path


class StartupLogHandler(logging.Handler):
    def __init__(self, bridge):
        super().__init__(logging.INFO)
        self.bridge = bridge

    def emit(self, record):
        try:
            self.bridge.message.emit(self.format(record))
        except RuntimeError:
            pass


class StartupController(QObject):
    message = pyqtSignal(str)

    def __init__(self, app, log_path: Path | None = None):
        super().__init__(app)
        from laitoxx.core.localization.i18n import translator
        from laitoxx.core.settings.app_settings import settings
        from laitoxx.interfaces.gui.startup_window import StartupWindow

        translator.set_language(settings.language)
        self.app = app
        self.window = None
        self.log_path = log_path
        self.cancelled = False
        self.exit_code = 0
        self.splash = StartupWindow()
        self.splash.cancelled.connect(self.cancel)
        self.message.connect(self.splash.append_log)
        self.handler = StartupLogHandler(self)
        logging.getLogger().addHandler(self.handler)
        self.app.aboutToQuit.connect(self.detach_log)

    def start(self):
        self.splash.show()
        QTimer.singleShot(0, self.prepare)

    def detach_log(self):
        logging.getLogger().removeHandler(self.handler)
        self.handler.close()

    def cancel(self):
        self.cancelled = True
        self.detach_log()
        self.app.quit()

    def report(self, value, key):
        from laitoxx.core.localization.i18n import translator

        self.splash.report(value, translator.get(key))


        self.app.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def prepare(self):
        if self.cancelled:
            return
        try:
            from laitoxx.core.settings.app_settings import settings
            from laitoxx.core.settings.network_manager import NetworkManager
            from laitoxx.core.settings.paths import ensure_runtime_dirs

            self.report(8, "startup_settings")
            ensure_runtime_dirs()
            NetworkManager.apply(settings.proxy)
            from laitoxx.interfaces.gui.vector_icons import icon
            self.app.setWindowIcon(icon("brand", "#c4b5fd"))
            QTimer.singleShot(0, self.agreement)
        except Exception as exc:
            self.fail(exc)

    def agreement(self):
        if self.cancelled:
            return
        try:
            from laitoxx.core.settings.tos import is_accepted

            self.report(18, "startup_agreement")
            if not is_accepted():
                from laitoxx.interfaces.gui.dialogs import UserAgreementDialog

                dialog = UserAgreementDialog(self.splash)
                if not (dialog.exec() and dialog.agreed):
                    self.splash.close()
                    return
            self.report(28, "startup_modules")
            QTimer.singleShot(0, self.build_workspace)
        except Exception as exc:
            self.fail(exc)

    def build_workspace(self):
        if self.cancelled:
            return
        try:
            from laitoxx.interfaces.gui.main_window import MainWindow

            self.window = MainWindow(progress=self.report)
            self.report(100, "startup_ready")
            QTimer.singleShot(0, self.reveal)
        except Exception as exc:
            self.fail(exc)

    def reveal(self):
        if self.cancelled:
            if self.window:
                self.window.close()
            return
        self.window.show()
        self.splash.finish()
        self.splash = None
        self.detach_log()
        from laitoxx.app.startup_services import StartupServices

        self.services = StartupServices(self.window)
        self.services.start()
        from laitoxx.app.idle_warmup import IdleWarmup

        # I warm modules and the web engine only while the user is idle, so early clicks never compete with them.
        self.warmup = IdleWarmup(self.app, WARM_MODULES, self.prewarm_web_engine)
        self.warmup.start()

    def prewarm_web_engine(self):
        from laitoxx.core.settings.app_settings import settings

        if settings.performance_mode:
            return
        try:
            from laitoxx.interfaces.gui.managed_web_map import prewarm_web_engine

            prewarm_web_engine()
        except Exception as exc:
            logging.info("Web engine prewarm skipped: %s", exc)

    def fail(self, exc):
        logging.exception("Application startup failed: %s", exc)
        self.exit_code = 1
        self.splash.fail(str(exc), str(self.log_path or ""))


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Laitoxx")
    from laitoxx.interfaces.gui.window_sizing import install_window_sizing

    app._window_sizer = install_window_sizing(app)
    controller = StartupController(app)
    controller.start()
    try:
        controller.log_path = configure_logging()
    except OSError as exc:
        controller.cancelled = True
        controller.fail(exc)
    result = app.exec()
    raise SystemExit(controller.exit_code or result)
