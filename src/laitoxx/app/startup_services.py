from __future__ import annotations

import logging
import os
import subprocess
import threading
import webbrowser
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication, QMessageBox

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.app_settings import settings

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROJECT_SITE = "https://laitoxx.wtf"


def git(*args: str) -> subprocess.CompletedProcess:
    from laitoxx.core.settings.network_manager import NetworkManager
    if NetworkManager.is_active() and any(arg in {"fetch", "pull", "push", "clone"} for arg in args):
        raise OSError("External Git network operations are disabled while proxy routing is active")
    environment = os.environ.copy()
    environment["GIT_TERMINAL_PROMPT"] = "0"
    environment["GIT_SSH_COMMAND"] = "ssh -oBatchMode=yes -oConnectTimeout=8"
    return subprocess.run(
        ["git", *args],
        cwd=PROJECT_ROOT,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def available_updates() -> int:
    if os.getenv("LAITOXX_PORTABLE") == "1":
        return 0
    if git("rev-parse", "--is-inside-work-tree").returncode:
        return 0
    if git("rev-parse", "--verify", "@{upstream}").returncode:
        return 0
    fetched = git("fetch", "--quiet")
    if fetched.returncode:
        logging.info("Update check unavailable.")
        return 0
    behind = git("rev-list", "--count", "HEAD..@{upstream}")
    return int(behind.stdout.strip() or "0") if not behind.returncode else 0


def install_update() -> bool:
    status = git("status", "--porcelain")
    if status.returncode or status.stdout.strip():
        return False
    return git("pull", "--ff-only").returncode == 0


class StartupServices(QObject):
    updates = pyqtSignal(int)
    installed = pyqtSignal(bool)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.stopped = threading.Event()
        self.updates.connect(self._offer_update)
        self.installed.connect(self._update_finished)
        QApplication.instance().aboutToQuit.connect(self.stopped.set)
        self.destroyed.connect(self.stopped.set)
        self.proxy = dict(settings.proxy)
        self.open_site = settings.open_website_on_startup

    def _emit(self, signal, value):
        if not self.stopped.is_set():
            try:
                signal.emit(value)
            except RuntimeError:
                pass

    def start(self):
        for work in (self._check_updates, self._check_network):
            threading.Thread(target=work, daemon=True, name="laitoxx-startup").start()

    def _check_updates(self):
        try:
            count = available_updates()
            if count:
                self._emit(self.updates, count)
        except (OSError, ValueError, subprocess.SubprocessError):
            logging.info("Update check skipped: Git or its remote is unavailable.")

    def _check_network(self):
        import requests

        from laitoxx.core.netcheck import CHECK_URLS
        from laitoxx.core.settings.network_manager import NetworkManager, build_proxies

        try:
            proxies = build_proxies(self.proxy)
            with requests.Session() as session:
                for label, url in CHECK_URLS:
                    if self.stopped.is_set():
                        return
                    try:
                        session.head(url, proxies=proxies, timeout=(2, 3))
                        logging.info("Connectivity: %s reachable", label)
                    except requests.RequestException:
                        logging.info("Connectivity: %s unavailable", label)
                if self.open_site and not self.stopped.is_set() and not NetworkManager.is_active():
                    try:
                        session.head(PROJECT_SITE, proxies=proxies, timeout=(2, 3))
                        if not self.stopped.is_set():
                            webbrowser.open(PROJECT_SITE)
                    except requests.RequestException:
                        logging.info("Project site unreachable, skipping auto-open.")
        except Exception:
            logging.exception("Background connectivity check failed")

    def _offer_update(self, count):
        if self.stopped.is_set() or not self.window.isVisible():
            return
        answer = QMessageBox.question(
            self.window,
            translator.get("startup_update_title"),
            translator.get("startup_update_prompt", count=count),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            threading.Thread(target=self._install, daemon=True, name="laitoxx-update").start()

    def _install(self):
        if self.stopped.is_set():
            return
        try:
            success = install_update()
        except (OSError, subprocess.SubprocessError):
            success = False
        self._emit(self.installed, success)

    def _update_finished(self, success):
        if self.stopped.is_set() or not self.window.isVisible():
            return
        key = "startup_updated" if success else "startup_update_failed"
        QMessageBox.information(self.window, translator.get("startup_update_title"), translator.get(key))
