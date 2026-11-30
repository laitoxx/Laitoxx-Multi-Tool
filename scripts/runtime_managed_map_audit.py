import os
import threading
from unittest.mock import patch

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, Qt, QTimer
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

from laitoxx.interfaces.gui.managed_web_map import configure_map_view, register_map_schemes

QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
register_map_schemes()


def pending_resource_close(app):
    view = QWebEngineView()
    configure_map_view(view)
    entered, release, completed = threading.Event(), threading.Event(), threading.Event()

    def fetch(*_):
        entered.set()
        release.wait(10)
        completed.set()
        return b"late", "application/javascript"

    def close_pending():
        if not entered.is_set():
            return
        poll.stop()
        sip.delete(view)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        release.set()
        QTimer.singleShot(100, app.quit)

    poll = QTimer()
    poll.timeout.connect(close_pending)
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(app.quit)
    try:
        with patch("laitoxx.interfaces.gui.managed_web_map._fetch", fetch):
            view.setHtml('<html><script src="https://resource.invalid/pending.js"></script></html>')
            poll.start(20)
            deadline.start(20000)
            app.exec()
    finally:
        release.set()
        poll.stop()
        deadline.stop()
    assert entered.is_set() and completed.wait(2)
    assert sip.isdeleted(view)
    app.processEvents()
    print("PASS map closes while a managed resource is in flight")


def main():
    app = QApplication(["managed-map-audit"])
    view = QWebEngineView()
    configure_map_view(view)
    calls, values = [], []

    def fetch(client, url):
        calls.append(url)
        return b'window.ltxAudit="loaded";', "application/javascript"

    def received(value):
        if value == "loaded":
            values.append(value)
            app.quit()

    poll = QTimer()
    poll.timeout.connect(lambda: view.page().runJavaScript("window.ltxAudit", received))
    with patch("laitoxx.interfaces.gui.managed_web_map._fetch", fetch):
        view.setHtml('<html><script src="https://resource.invalid/example.js"></script></html>')
        poll.start(200)
        QTimer.singleShot(20000, app.quit)
        app.exec()
        poll.stop()
    sip.delete(view)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert values == ["loaded"] and calls == ["https://resource.invalid/example.js"], (values, calls)
    assert "--proxy-server=http://127.0.0.1:9" in os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]
    pending_resource_close(app)
    print("PASS Chromium resources reach the managed handler and page/profile destruction completes")


if __name__ == "__main__":
    main()
