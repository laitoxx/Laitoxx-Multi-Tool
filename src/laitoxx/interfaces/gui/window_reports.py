from __future__ import annotations

import base64
import mimetypes
import os

from PyQt6.QtWidgets import QDialogButtonBox

from laitoxx.app.reporting import data_report

from .report_export import report_button

MAX_EMBEDDED_IMAGE = 1_500_000


def image_data_uri(path: str, limit: int = MAX_EMBEDDED_IMAGE) -> str:
    try:
        if not path or not os.path.isfile(path) or os.path.getsize(path) > limit:
            return ""
        mime = mimetypes.guess_type(path)[0] or "image/png"
        if not mime.startswith("image/"):
            return ""
        with open(path, "rb") as handle:
            return f"data:{mime};base64," + base64.b64encode(handle.read()).decode("ascii")
    except OSError:
        return ""


def google_payload(dialog) -> dict:
    operators = []
    for name, checkbox in dialog.operator_checkboxes.items():
        value = dialog.operator_inputs[name].text().strip()
        if checkbox.isChecked() and value:
            operators.append((name, value, dialog._format_operator(name, value)))
    return {"query": dialog.query_preview.toPlainText().strip(), "base": dialog.base_query_input.text().strip(),
            "operators": operators, "engines": list(dialog.selected_engines)}


def attach_google_report(dialog):
    box = dialog.search_button.parent()
    button = report_button(dialog, lambda: data_report("google_osint", google_payload(dialog)) if dialog.query_preview.toPlainText().strip() else None)
    if isinstance(box, QDialogButtonBox):
        box.addButton(button, QDialogButtonBox.ButtonRole.ActionRole)
    return dialog


def thumbnail_uri(path: str, size: int = 720) -> str:
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PyQt6.QtGui import QImage

    image = QImage(path) if path and os.path.isfile(path) else QImage()
    if image.isNull():
        return ""
    if max(image.width(), image.height()) > size:
        image = image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(bytes(data)).decode("ascii")


def _widget_texts(layout) -> list[str]:
    from PyQt6.QtWidgets import QLabel, QPlainTextEdit, QTextEdit

    texts = []
    if layout is None:
        return texts
    for index in range(layout.count()):
        widget = layout.itemAt(index).widget()
        if widget is None:
            continue
        for child in [widget, *widget.findChildren(QTextEdit), *widget.findChildren(QPlainTextEdit), *widget.findChildren(QLabel)]:
            if isinstance(child, (QTextEdit, QPlainTextEdit)):
                texts.append(child.toPlainText())
            elif isinstance(child, QLabel) and len(child.text()) > 40:
                from PyQt6.QtGui import QTextDocument

                document = QTextDocument()
                document.setHtml(child.text())
                texts.append(document.toPlainText())
    return list(dict.fromkeys(text for text in texts if text.strip()))


def image_search_report(window):
    path = getattr(window, "_file_path", "") or ""
    if not path:
        return None
    original = getattr(window, "_pil_original", None)
    dimensions = f"{original.width} x {original.height}" if original is not None else ""
    return data_report("image_search", {
        "path": path, "size": os.path.getsize(path) if os.path.isfile(path) else 0, "dimensions": dimensions,
        "thumbnail": thumbnail_uri(path), "hashes": dict(getattr(window, "_hashes", {}) or {}),
        "search_urls": dict(getattr(window, "_search_urls", {}) or {}), "analyses": _widget_texts(getattr(window, "_results_layout", None)),
    })


def metadata_report(window):
    path = getattr(window, "current_filepath", None)
    metadata = getattr(window, "current_metadata", None) or {}
    if not path or not metadata:
        return None
    from laitoxx.features.utilities.metadata_viewer.forensics import MetadataForensics

    return data_report("metadata_viewer", {
        "path": path, "size": os.path.getsize(path) if os.path.isfile(path) else 0, "metadata": metadata,
        "identity": getattr(window, "current_identity", {}) or {}, "privacy": MetadataForensics.calculate_privacy_score(metadata),
        "anomalies": MetadataForensics.detect_anomalies(metadata), "thumbnail": thumbnail_uri(path),
    })


def steganography_report(window):
    image = window.image_input.text().strip()
    if not image:
        return None
    output = window.extracted_output.toPlainText() if window.extracted_output.isVisible() or window.extracted_output.toPlainText() else ""
    encoded = getattr(window, "encoded_image_path", "") or ""
    method = getattr(window, "method_combo", None)
    return data_report("steganography", {
        "image": image, "mode": window.mode_combo.currentText(), "method": method.currentText() if method is not None else "",
        "encrypted": window.encryption_check.isChecked(), "capacity": window.capacity_bar.maximum(), "used": window.capacity_bar.value(),
        "recommendation": window.recommendation_lbl.text() if hasattr(window, "recommendation_lbl") else "",
        "output": output, "encoded": encoded, "cover_thumbnail": thumbnail_uri(image), "result_thumbnail": thumbnail_uri(encoded),
    })


def cognipass_report(window):
    result = getattr(window, "_last_result", None)
    if result is None:
        return None
    from dataclasses import asdict

    profile = asdict(window._profile())
    profile.pop("output_path", None)
    return data_report("cognipass", {"profile": profile, "preview": list(result.preview), "line_count": result.line_count,
                                     "file_size": result.file_size, "output_path": str(result.output_path)})


class UsernameReportMixin:
    def _report_payload(self) -> dict | None:
        results = getattr(self, "_results", None) or []
        if not results:
            return None
        rows = [{
            "site": r.site_name, "url": r.url, "profile_url": r.profile_url or "", "category": r.category, "status": r.status,
            "confidence": r.confidence_pct, "evidence": "; ".join(r.evidence), "display_name": r.display_name,
            "account_id": r.account_id, "observed_username": r.observed_username,
            "profile_facts": dict(r.profile_facts), "profile_links": list(r.profile_links),
        } for r in results]
        avatars = []
        for site, path in (getattr(self, "_avatar_paths", None) or {}).items():
            uri = image_data_uri(path, 400_000)
            if uri:
                avatars.append({"site": site, "src": uri})
        return {"username": self._username_input.text().strip(), "results": rows, "avatars": avatars,
                "database": self._db.health_summary() if hasattr(self, "_db") else "",
                "account_correlations": getattr(self, "_account_comparisons", []),
                "confidence_scope": "Account existence only; identity is assessed separately"}

    def _build_report(self):
        payload = self._report_payload()
        return data_report("username_osint", payload) if payload else None

    def _make_report_button(self):
        return report_button(self, self._build_report)
