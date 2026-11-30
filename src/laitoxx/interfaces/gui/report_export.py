from __future__ import annotations

import logging
import re
import tempfile
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QEventLoop, QMarginsF, QTimer, QUrl
from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox, QWidget

from laitoxx.core.localization.i18n import translator
from laitoxx.shared.reports import Report, render_html

PDF_FILTER = "PDF document (*.pdf)"
HTML_FILTER = "HTML document (*.html)"


def safe_filename(*parts: str) -> str:
    text = "_".join(part for part in parts if part)
    text = re.sub(r"[^\w.-]+", "_", text, flags=re.UNICODE).strip("._")
    return (text or "laitoxx_report")[:90]


def write_html(report: Report, path: str | Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(render_html(report), encoding="utf-8")
    return destination


def _layout() -> QPageLayout:
    # I pass the margins here because Qt sends explicit margins to Chromium, which then ignores CSS @page margins.
    return QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(14, 14, 14, 14),
                       QPageLayout.Unit.Millimeter)


def _print_with_webengine(html: str, destination: Path, timeout_ms: int) -> bool:
    try:
        from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    except ImportError:
        return False
    loop = QEventLoop()
    state = {"ok": False, "loaded": False}
    with tempfile.TemporaryDirectory(prefix="ltx-report-") as directory:
        # I load from a file because setHtml rejects documents above 2 MB, which embedded images exceed quickly.
        source = Path(directory) / "report.html"
        source.write_text(html, encoding="utf-8")
        profile = QWebEngineProfile()
        page = QWebEnginePage(profile)

        def loaded(ok: bool) -> None:
            if state["loaded"]:
                return
            state["loaded"] = True
            if not ok:
                loop.quit()
                return
            QTimer.singleShot(250, lambda: page.printToPdf(str(destination), _layout()))

        def printed(_path: str, ok: bool) -> None:
            state["ok"] = ok
            loop.quit()

        page.loadFinished.connect(loaded)
        page.pdfPrintingFinished.connect(printed)
        QTimer.singleShot(timeout_ms, loop.quit)
        page.load(QUrl.fromLocalFile(str(source)))
        loop.exec()
        page.deleteLater()
        profile.deleteLater()
    return state["ok"] and destination.is_file() and destination.stat().st_size > 0


def _print_with_document(html: str, destination: Path) -> bool:
    from PyQt6.QtGui import QTextDocument
    from PyQt6.QtPrintSupport import QPrinter

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(destination))
    printer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(14, 14, 14, 14)))
    document = QTextDocument()
    document.setHtml(html)
    document.print(printer)
    return destination.is_file() and destination.stat().st_size > 0


def write_pdf(report: Report, path: str | Path, timeout_ms: int = 60000) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    html = render_html(report)
    if _print_with_webengine(html, destination, timeout_ms) or _print_with_document(html, destination):
        return destination
    raise OSError("PDF rendering failed")


def export_report(parent: QWidget | None, report: Report | Callable[[], Report | None], default_name: str = "") -> Path | None:
    try:
        report = report() if callable(report) else report
    except Exception as error:
        logging.error("Report preparation failed", exc_info=True)
        QMessageBox.warning(parent, translator.get("report_export"), str(error))
        return None
    if report is None:
        QMessageBox.information(parent, translator.get("report_export"), translator.get("report_export_empty"))
        return None
    name = default_name or safe_filename(report.kind, report.subject or report.title)
    path, selected = QFileDialog.getSaveFileName(parent, translator.get("report_export"), name + ".pdf", f"{PDF_FILTER};;{HTML_FILTER}")
    if not path:
        return None
    suffix = Path(path).suffix.lower()
    if suffix not in (".pdf", ".html", ".htm"):
        path += ".html" if selected == HTML_FILTER else ".pdf"
        suffix = Path(path).suffix.lower()
    QApplication.setOverrideCursor(_busy_cursor())
    try:
        destination = write_pdf(report, path) if suffix == ".pdf" else write_html(report, path)
    except Exception as error:
        logging.error("Report export failed", exc_info=True)
        QMessageBox.warning(parent, translator.get("report_export"), str(error))
        return None
    finally:
        QApplication.restoreOverrideCursor()
    QMessageBox.information(parent, translator.get("report_export"), translator.get("report_export_done").format(path=destination))
    return destination


def _busy_cursor():
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QCursor

    return QCursor(Qt.CursorShape.WaitCursor)


def report_button(parent: QWidget, factory: Callable[[], Report | None], name: Callable[[], str] | None = None):
    from .motion import AnimatedButton

    button = AnimatedButton(translator.get("report_export"))
    button.setToolTip(translator.get("report_export_tip"))
    button.clicked.connect(lambda: export_report(parent, factory, name() if name else ""))
    return button
