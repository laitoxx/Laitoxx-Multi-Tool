from __future__ import annotations

import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, Qt, QThread
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from laitoxx.interfaces.gui.interaction_effects import InteractionPulse
from laitoxx.interfaces.gui.tool_input_controller import ToolInputController
from laitoxx.interfaces.gui.worker_io import stop_and_detach_thread
from laitoxx.interfaces.gui.worker_task import _live_tasks


def events():
    QApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def until(predicate, timeout=15):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        events()
        time.sleep(0.005)
    events()
    assert predicate(), "Background task did not settle"


def google_menu(host):
    controller = ToolInputController(host)
    controller._open_special("google_osint")
    window = host._google_osint_window
    window.base_query_input.setText("example.org")
    assert window.query_preview.toPlainText() == "example.org"
    assert window.layout() is not None
    controller._open_special("google_osint")
    assert host._google_osint_window is window
    window.reject()
    events()
    assert host._google_osint_window is None
    controller._open_special("google_osint")
    host._google_osint_window.close()
    events()


def image_tasks(host):
    controller = ToolInputController(host)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "fixture.png"
        Image.new("RGB", (64, 64), (80, 90, 100)).save(path)
        controller._open_special("image_search")
        window = host._image_search_window
        window._load_file(str(path))
        until(lambda: not _live_tasks)
        assert "SHA-256" in window._hashes
        assert not window._preview_label.pixmap().isNull()
        window._load_file(str(path))
        until(lambda: not _live_tasks)
        window.update_theme({"accent_color": "#bd93f9"})
        window._switch_tool("editor")
        window._sliders["brightness"].setValue(10)
        window._switch_tool("search")
        events()
        window._apply_edits()
        response = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"url": "https://example.org/image.jpg"})
        with patch("laitoxx.interfaces.gui._image_workers._requests.post", return_value=response):
            window._start_search()
            until(lambda: not _live_tasks)
        window.update_theme({"accent_color": "#3c64c8", "text_area_text_color": "#172632"})
        copy_buttons = [button for button in window.findChildren(QPushButton) if button.toolTip() == "Copy link"]
        for button in copy_buttons:
            button.click()
        assert window._search_urls and all("image.jpg" in url for url in window._search_urls.values())
        response.json = lambda: {"url": ""}
        with patch("laitoxx.interfaces.gui._image_workers._requests.post", return_value=response):
            window._switch_tool("search")
            window._start_search()
            until(lambda: not _live_tasks)
        assert "URL" in " ".join(label.text() for label in window.findChildren(QLabel))
        started, release = threading.Event(), threading.Event()

        def upload(*_args, **_kwargs):
            started.set()
            release.wait(5)
            return response

        with patch("laitoxx.interfaces.gui._image_workers._requests.post", upload):
            window._start_search()
            until(started.is_set)
            task = window._tasks["search"]
            window._start_search()
            assert window._tasks["search"] is task
            window._load_file(str(path))
            window._start_forensics()
            window.reject()
            events()
            assert sip.isdeleted(window)
            release.set()
            until(lambda: not _live_tasks)


def ip_tasks(host):
    from laitoxx.interfaces.gui import network_info_window as module

    controller = ToolInputController(host)
    with patch.object(module, "QWebEngineView", None):
        controller._open_special("network_info_ip")
        window = host._network_info_ip_window
        window.input_field.setText("192.0.2.1")
        with patch("laitoxx.features.network.ip_info.get_ip", lambda data: print(data["ip"])):
            window.run_search()
            until(lambda: not _live_tasks)
            assert "192.0.2.1" in window.console_output.toPlainText()
            window.run_search()
            until(lambda: not _live_tasks)
        window.close()
        events()
        assert host._network_info_ip_window is None
        controller._open_special("network_info_ip")
        window = host._network_info_ip_window
        window.input_field.setText("192.0.2.2")
        started, release = threading.Event(), threading.Event()

        def slow(_data):
            started.set()
            release.wait(5)
            print("late result")

        with patch("laitoxx.features.network.ip_info.get_ip", slow):
            window.run_search()
            until(started.is_set)
            window.reject()
            events()
            assert sip.isdeleted(window)
            release.set()
            until(lambda: not _live_tasks)


def deleted_objects(host):
    thread = QThread()
    sip.delete(thread)
    stop_and_detach_thread(thread)
    stop_and_detach_thread(thread)
    target = QWidget(host)
    pulse = InteractionPulse(target, "focus_pulse", "#bd93f9")
    pulse.finish()
    pulse.finish()
    events()
    pulse.finish()
    target.deleteLater()
    events()


def main():
    app = QApplication(["window-lifecycle-audit"])
    app.setQuitOnLastWindowClosed(False)
    errors = []
    def record_error(*args):
        errors.append(args)
        sys.__excepthook__(*args)

    sys.excepthook = record_error
    host = QWidget()
    host.theme_data = {}
    for case in (google_menu, image_tasks, ip_tasks, deleted_objects):
        case(host)
        assert not errors, errors
        print(f"PASS {case.__name__}")
    host.deleteLater()
    events()
    print("cases=4 failed=0")


if __name__ == "__main__":
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    main()
