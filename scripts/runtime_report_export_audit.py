import os
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from laitoxx.app.reporting import CONSOLE_BUILDERS, DATA_BUILDERS, TOOL_KINDS, console_report, data_report
from laitoxx.app.tool_registry import TOOL_REGISTRY
from laitoxx.shared.reports import STYLES, Report, render_html
from laitoxx.shared.reports.text_parser import parse_console

CONSOLE_SAMPLES = {
    "IOC Extractor": "URLs (1):\n  [URL] http://evil.example/x\n\nIP addresses (1):\n  [IP] 8.8.8.8\n\nTotal: 2",
    "Text Hasher": "Algorithm: sha256\nOriginal Text: hi\nHashed Text: 8f434346648f6b96df89dda901c5176b10a6d83961dd3c1ac88b59b2dc327aa4",
    "Hash Identifier": "Possible hash types for 'x':\n- MD5\n- NTLM",
    "JWT Analyzer": "┌─[ Header ]──\n  - alg           none\n├─[ Payload ]──\n  - exp           1  EXPIRED",
    "CIDR Calculator": "┌─[ Network Info ]──\n  - CIDR                  10.0.0.0/30\n  - Usable hosts          2",
}


def check_catalog() -> None:
    for name in TOOL_REGISTRY:
        kind = TOOL_KINDS.get(name)
        assert kind, f"{name} has no report kind"
        assert kind in STYLES, f"{name} has no report style"
        assert name in CONSOLE_BUILDERS or kind in DATA_BUILDERS, f"{name} has no report builder"
    designs = {(style.family, style.accent, style.motif, style.label) for style in STYLES.values()}
    assert len(designs) == len(STYLES), "Two report types share the same design"


def check_console() -> None:
    for tool, output in CONSOLE_SAMPLES.items():
        report = console_report(tool, {"text": "<script>alert(1)</script>"}, output)
        page = render_html(report)
        assert page.startswith("<!doctype html>") and "<script>alert" not in page, tool
        assert report.kind == TOOL_KINDS[tool] and report.sections, tool
    assert console_report("Text Hasher", None, "   ") is None
    sections = parse_console("│ Country : US\n│ Prefixes : 3\n│   1.0.0.0/24\n│   2.0.0.0/24\n[x] failure\n[OK] Inspection complete.")
    rendered = render_html(Report("check_ip", "t", sections=sections))
    assert "1.0.0.0/24" in rendered and "Inspection complete" not in rendered and "failure" in rendered


def check_data() -> None:
    samples = {
        "masscan": {"target": "t", "options": {}, "observations": [{"ip": "203.0.113.5", "port": 3389, "service": "rdp"}]},
        "google_osint": {"query": "site:example.com", "operators": [], "engines": ["google"]},
        "cognipass": {"profile": {"first_name": "A"}, "preview": ["A1990"], "line_count": 1, "file_size": 6},
        "telegram": {
            "kind": "user", "id": 1, "title": "A", "usernames": ["a"], "link": "https://t.me/a", "dc": 2, "about": "", "flags": [],
            "details": {"last_seen": "hidden"}, "photos": [], "linked": [], "collected_at": "2026-01-01T00:00:00+00:00"},
        "minecraft": {"query": "Steve", "identity": {"username": "Steve", "aliases": ["Steve"]}, "servers": [], "sources": []},
        "tongue": {"target": "EQ", "summary": {"x": 1}, "graph": {"nodes": [{"id": "a", "type": "seed"}, {"id": "b"}], "edges": [{"source": "a", "target": "b"}]}},
    }
    for kind, payload in samples.items():
        report = data_report(kind, payload)
        page = render_html(report)
        assert f"family-{STYLES[kind].family}" in page and report.title in page, kind
    assert data_report("masscan", None) is None


def check_files() -> None:
    from PyQt6.QtCore import QCoreApplication, Qt

    # I mirror bootstrap: QtWebEngine must be initialised before the application object exists.
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    try:
        from PyQt6 import QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass
    from PyQt6.QtWidgets import QApplication

    from laitoxx.interfaces.gui.report_export import write_html, write_pdf

    app = QApplication.instance() or QApplication(["laitoxx-report-audit"])
    report = console_report("IOC Extractor", "x", CONSOLE_SAMPLES["IOC Extractor"])
    with tempfile.TemporaryDirectory() as directory:
        html = write_html(report, Path(directory) / "r.html")
        pdf = write_pdf(report, Path(directory) / "r.pdf", timeout_ms=30000)
        assert html.read_text(encoding="utf-8").startswith("<!doctype html>")
        assert pdf.read_bytes()[:5] == b"%PDF-"
    app.processEvents()


def main() -> None:
    check_catalog()
    check_console()
    check_data()
    check_files()
    print(f"PASS report styles for {len(STYLES)} kinds, builders for {len(TOOL_REGISTRY)} tools, escaping, parsing, HTML and PDF output")


if __name__ == "__main__":
    main()
