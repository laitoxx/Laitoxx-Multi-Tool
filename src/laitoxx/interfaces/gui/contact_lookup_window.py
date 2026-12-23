import json

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QMessageBox,
    QTableWidgetItem,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.contact_lookup.catalog import lookup_url, normalize_query
from laitoxx.features.osint.contact_lookup.models import LookupResult
from laitoxx.features.osint.contact_lookup.presentation import reason_text, status_text
from laitoxx.features.osint.contact_lookup.registration import registration_sources
from laitoxx.features.osint.contact_lookup.service import sources_for
from laitoxx.features.osint.leakosint.config import load_config

from .contact_lookup_layout import ContactWorkspaceMixin
from .contact_lookup_worker import ContactLookupWorker
from .design_system import build_workspace_qss, resolved_theme
from .leakosint_panel import LeakGeocodeWorker
from .secondary_windows import polish_window
from .vector_icons import icon_color


class ContactLookupWindow(ContactWorkspaceMixin, QDialog):
    def __init__(self, parent=None, *, kind="email", theme_data=None):
        super().__init__(parent)
        self.kind, self.theme_data = kind, theme_data or {}
        self.sources = sources_for(kind)
        self.source_ids = {s.id for s in self.sources}
        self.results, self.rows, self.report = {}, {}, {}
        self.worker = None
        self.geocode_worker = None
        self._build_workspace()

    def update_theme(self, theme):
        self.theme_data = dict(theme)
        self.setStyleSheet(build_workspace_qss(theme))
        polish_window(self, theme)
        if self.phone_overview is not None:
            self.phone_overview.update_theme(theme)
        self.leak_panel.update_theme(theme)
        for result in self.results.values():
            self._render_row(result)

    def start_search(self):
        if self.worker is not None:
            return
        try:
            query = normalize_query(self.input.text(), self.kind)
        except ValueError as error:
            self.message.setText(str(error))
            return
        registration = self.registration_toggle.isChecked()
        sources = [source for source in self.sources if source.id in self.source_ids]
        if registration:
            sources += registration_sources(self.kind)
        if not sources:
            self.message.setText(translator.get("contact_select_sources"))
            return
        self.input.setText(query)
        self.results.clear()
        self.rows.clear()
        self.details.clear()
        self.domain_text.clear()
        if self.phone_overview is not None:
            self.phone_overview.clear()
        self.table.setRowCount(0)
        self.report = {"query": query, "kind": self.kind}
        for source in sources:
            self.receive_result(LookupResult(source.id, source.name, query, lookup_url(source, query), reason="pending"))
        self.progress.setRange(0, len(sources))
        self.progress.setValue(0)
        self.message.setText(translator.get("contact_running"))
        self._set_running(True)
        self.worker = ContactLookupWorker(query, self.kind, self.source_ids.copy(), registration)
        self.worker.result_ready.connect(self.receive_result)
        self.worker.avatar_ready.connect(self.details.set_avatar)
        self.worker.report_ready.connect(self._report_ready)
        self.worker.domain_ready.connect(self._domain_ready)
        self.worker.phone_ready.connect(self._phone_ready)
        self.worker.failed.connect(self._failed)
        self.worker.finished.connect(self._finished)
        self.worker.launch()
        self._cancel_geocode()
        if self.leak_toggle.isChecked() and self.leak_toggle.isEnabled():
            self.tabs.setTabText(self.leak_tab_index, "LeakOSINT")
            self.leak_panel.run(query, push=False)

    def receive_result(self, result):
        data = result.to_dict() if isinstance(result, LookupResult) else result
        self.results[data["source_id"]] = data
        self._render_row(data)
        self.progress.setValue(sum(r["reason"] != "pending" for r in self.results.values()))
        for status, card in self.metrics.items():
            card.value.setText(str(sum(r["status"] == status for r in self.results.values())))
        self.apply_filter()
        if self.details.current and self.details.current["source_id"] == data["source_id"]:
            self.details.show_result(data)

    def _render_row(self, data):
        key = data["source_id"]
        if key not in self.rows:
            self.rows[key] = self.table.rowCount()
            self.table.insertRow(self.table.rowCount())
        row = self.rows[key]
        values = [data["source"], status_text(data["status"]), "; ".join(data["information"]) or reason_text(data["reason"])]
        theme = resolved_theme(self.theme_data)
        color = theme["accent_color"] if data["status"] == "found" else theme["text_secondary_color"]
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setToolTip(value)
            if column == 1:
                item.setForeground(icon_color(color))
            self.table.setItem(row, column, item)

    def apply_filter(self):
        status = self.filter.currentData()
        for key, row in self.rows.items():
            self.table.setRowHidden(row, bool(status and self.results[key]["status"] != status))

    def select_result(self):
        item = self.table.item(self.table.currentRow(), 0)
        if item:
            self.details.show_result(self.results[item.data(Qt.ItemDataRole.UserRole)])

    def _set_running(self, running):
        for widget in (self.input, self.start_button, self.sources_button, self.registration_toggle):
            widget.setEnabled(not running)
        self.stop_button.setEnabled(running)

    def cancel_search(self):
        if self.worker:
            self.worker.cancel()
            self.stop_button.setEnabled(False)
            self.message.setText(translator.get("contact_cancelling"))

    def _phone_ready(self, profile):
        self.report["phone_profile"] = profile
        if self.phone_overview is not None:
            self.phone_overview.populate(profile)

    def _domain_ready(self, domain):
        self.report["mail_domain"] = domain
        self.domain_text.setPlainText(json.dumps(domain, ensure_ascii=False, indent=2))

    def _report_ready(self, report):
        self.report.update(report)
        self.message.setText(translator.get("contact_cancelled" if report["cancelled"] else "contact_complete"))

    def _failed(self, error):
        self.message.setText(error)

    def _finished(self):
        self.worker = None
        self._set_running(False)
        for data in list(self.results.values()):
            if data["reason"] == "pending":
                data["reason"] = "cancelled"
                self.receive_result(data)

    def refresh_leakosint(self):
        config = load_config()
        attribute = "use_in_phone" if self.kind == "phone" else "use_in_email"
        self.leak_toggle.setEnabled(config.configured)
        self.leak_toggle.setChecked(config.configured and getattr(config, attribute))
        if not config.configured:
            self.leak_toggle.setToolTip(translator.get("lk_toggle_disabled"))
        self.leak_panel.refresh_configuration()

    def open_leakosint_settings(self):
        from .leakosint_settings import LeakOsintSettingsDialog

        LeakOsintSettingsDialog(self, self.theme_data).exec()
        self.refresh_leakosint()
        host = self.parent()
        if host is not None and hasattr(host, "_on_integrations_changed"):
            host._on_integrations_changed()

    def _leak_report(self, report):
        count = len(report.databases)
        self.tabs.setTabText(self.leak_tab_index, f"LeakOSINT ({count})" if count else "LeakOSINT")
        self.report["leakosint"] = report.to_dict()
        if self.phone_overview is None:
            return
        self._cancel_geocode()
        self.phone_overview.clear_leak_layers()
        self.phone_overview.set_leak_summary(report)
        if report.addresses and load_config().geocode_addresses:
            country = (self.report.get("phone_profile") or {}).get("country_code", "")
            worker = LeakGeocodeWorker(report.addresses, country, translator.language)
            worker.layer_ready.connect(self.phone_overview.add_leak_layer)
            self.geocode_worker = worker
            worker.launch()

    def _cancel_geocode(self):
        if self.geocode_worker is not None:
            self.geocode_worker.cancel()
            self.geocode_worker = None

    def report_text(self):
        return json.dumps({**self.report, "results": list(self.results.values())}, ensure_ascii=False, indent=2)

    def build_report(self):
        from laitoxx.app.reporting import data_report

        if not self.results:
            return None
        return data_report(f"{self.kind}_osint", {**self.report, "kind": self.kind, "results": list(self.results.values())})

    def copy_report(self):
        QApplication.clipboard().setText(self.report_text())

    def export_report(self):
        path, _ = QFileDialog.getSaveFileName(self, translator.get("contact_export"), "contact-report.json", "JSON (*.json)")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(self.report_text())
            except OSError as error:
                QMessageBox.warning(self, self.windowTitle(), str(error))

    def open_source(self):
        if self.details.current and self.details.current["url"]:
            QDesktopServices.openUrl(QUrl(self.details.current["url"]))

    def done(self, code):
        self.cancel_search()
        self.leak_panel.cancel()
        self._cancel_geocode()
        super().done(code)

    def closeEvent(self, event):
        self.cancel_search()
        self.leak_panel.cancel()
        self._cancel_geocode()
        super().closeEvent(event)
