from __future__ import annotations

import io
import json
import os
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QLabel

from laitoxx.app.tool_registry import TOOL_REGISTRY
from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.contact_lookup.models import LookupResult
from laitoxx.interfaces.gui import contact_lookup_worker as workers
from laitoxx.interfaces.gui.contact_lookup_window import ContactLookupWindow
from laitoxx.interfaces.gui.tool_input_controller import ToolInputController


def spin(app, condition, timeout=3):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if condition():
            return
        time.sleep(0.005)
    raise AssertionError("Qt callback timed out")


def portrait():
    image = Image.new("RGB", (128, 128), "#274161")
    draw = ImageDraw.Draw(image)
    draw.ellipse((42, 22, 86, 66), fill="#abd5ff")
    draw.rounded_rectangle((22, 72, 106, 138), radius=35, fill="#abd5ff")
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def demo_results(query, kind, **kwargs):
    results = [LookupResult("duolingo", "Duolingo", query, "https://www.duolingo.com/profile/demo",
                            status="found", reason="parsed", http_status=200,
                            information=["Публичный профиль: Demo Analyst"],
                            profiles=[{"name": "Demo Analyst", "url": "https://www.duolingo.com/profile/demo",
                                       "avatar_url": "https://images.example.org/demo.png", "association": "email_search_result"}]),
               LookupResult("github_email", "GitHub commits", query, "https://github.com/search",
                            status="no_data", reason="explicit_empty", http_status=200),
               LookupResult("viewdns", "ViewDNS", query, "https://viewdns.info/reversewhois/",
                            reason="http_403", http_status=403)]
    for result in results:
        kwargs["on_result"](result)
    return {"query": query, "kind": kind, "results": [r.to_dict() for r in results], "cancelled": False}


def window_results(app):
    from laitoxx.features.osint import email_osint

    window = ContactLookupWindow(kind="email")
    window.source_ids = {"duolingo", "github_email", "viewdns"}
    window.input.setText("analyst@example.org")
    thumb_threads = []

    def thumb(_url, _cancelled):
        thumb_threads.append(threading.current_thread())
        return portrait()

    with patch.object(workers, "lookup_contacts", demo_results), patch.object(workers, "thumbnail", thumb), patch.object(email_osint, "inspect_mail_domain", return_value={"mx": ["10 mail.example.org"], "spf": [], "dmarc": []}):
        window.show()
        window.start_search()
        spin(app, lambda: window.worker is None)
    assert len(window.results) == 3 and window.progress.value() == 3
    assert window.table.item(window.rows["viewdns"], 1).foreground().color().lightness() > 60
    assert window.metrics["found"].value.text() == "1"
    assert thumb_threads and thumb_threads[0] is not threading.main_thread()
    assert "mail.example.org" in window.domain_text.toPlainText()
    window.table.selectRow(window.rows["duolingo"])
    app.processEvents()
    assert any(label.pixmap() and not label.pixmap().isNull() for label in window.details.findChildren(QLabel))
    assert "Demo Analyst" in window.details.text.toPlainText()
    window.filter.setCurrentIndex(window.filter.findData("found"))
    app.processEvents()
    assert window.table.isRowHidden(window.rows["viewdns"])
    assert not window.table.isRowHidden(window.rows["duolingo"])
    data = json.loads(window.report_text())
    assert len(data["results"]) == 3 and data["mail_domain"]["mx"]
    window.copy_report()
    assert json.loads(QApplication.clipboard().text())["query"] == "analyst@example.org"
    window.filter.setCurrentIndex(0)
    window.update_theme({"accent_color": "#57b8cc"})
    app.processEvents()
    if "--snapshot" in sys.argv:
        folder = Path("docs/images")
        folder.mkdir(exist_ok=True)
        window.grab().save(str(folder / "contact_lookup.png"))
    window.close()
    app.processEvents()
    print("PASS email states, filters, structured export, DNS, background portraits and theme refresh")


def closing_and_routing(app):
    stopped = threading.Event()
    started = threading.Event()

    def pending(query, kind, *, cancelled, **_kwargs):
        started.set()
        while not cancelled():
            time.sleep(0.005)
        stopped.set()
        return {"query": query, "kind": kind, "cancelled": True, "results": []}

    window = ContactLookupWindow(kind="phone")
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    window.input.setText("+79990000000")
    with patch.object(workers, "lookup_contacts", pending), patch.object(workers.ContactLookupWorker, "_phone_profile", return_value=None):
        window.show()
        window.start_search()
        spin(app, started.is_set)
        before = time.monotonic()
        window.close()
        assert time.monotonic() - before < 0.2
        spin(app, lambda: stopped.is_set() and not workers._JOBS)
    host = ContactLookupWindow(kind="phone")
    controller = ToolInputController(host)
    for name in ("Phone OSINT", "Email OSINT"):
        result, accepted = controller.collect(name, TOOL_REGISTRY[name])
        assert accepted and result is controller.OPENED_WINDOW
    assert host._contact_email_window.kind == "email" and host._contact_phone_window.kind == "phone"

    existing = host._contact_phone_window
    controller.collect("Phone OSINT", TOOL_REGISTRY["Phone OSINT"])
    assert host._contact_phone_window is existing
    host._contact_email_window.close()
    host._contact_phone_window.close()
    host.close()
    app.processEvents()
    print("PASS nonblocking close/cancel, worker lifetime and phone/email menu routes")


def image_bounds():
    class ImageClient:
        def __init__(self, *_args, **_kwargs):
            pass

        def download(self, _url, *, limit):
            assert limit == 1_500_000
            return 200, {"Content-Type": "image/png"}, portrait(), "https://images.example.org/demo.png"

        def close(self):
            pass

    with patch.object(workers, "Transport", ImageClient):
        data = workers.thumbnail("https://images.example.org/demo.png", lambda: False)
    with Image.open(io.BytesIO(data)) as image:
        assert image.size == (128, 128) and image.format == "PNG"
    with patch.object(ImageClient, "download", return_value=(200, {"Content-Type": "text/html"}, b"<h1>error</h1>", "https://example.org")), patch.object(workers, "Transport", ImageClient):
        assert workers.thumbnail("https://example.org", lambda: False) == b""
    print("PASS portrait raster decoding, thumbnail size and non-image rejection")


def portrait_deduplication(app):
    worker = workers.ContactLookupWorker("analyst@example.org", "email", set())
    delivered = []
    worker.avatar_ready.connect(lambda source, index, data: delivered.append((source, index, data)))
    report = {"results": [{"source_id": source, "profiles": [{"avatar_url": "https://images.example.org/same.png"}]}
                          for source in ("first", "second")]}
    with patch.object(workers, "thumbnail", return_value=b"same-thumbnail") as download:
        worker._portraits(report)
    assert download.call_count == 1
    assert delivered == [("first", 0, b"same-thumbnail"), ("second", 0, b"same-thumbnail")]
    worker.deleteLater()
    app.processEvents()
    print("PASS shared portrait URL downloads once and reaches both attributed results")


def main():
    translator.set_language("ru")
    app = QApplication.instance() or QApplication([])
    image_bounds()
    portrait_deduplication(app)
    window_results(app)
    closing_and_routing(app)
    print("contact GUI runtime audit passed")


if __name__ == "__main__":
    main()
