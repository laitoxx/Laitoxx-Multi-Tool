# ruff: noqa: F405

from .design_system import apply_stylesheet
from .network_info_window_context import *  # noqa: F403


class NetworkInfoWindowMixin1:
    def _apply_theme(self):
        td = resolved_theme(self.theme_data)
        bg = td["surface_base_color"]
        fg = td["text_primary_color"]
        bdr = td["border_subtle_color"]


        # I compose one stylesheet with object-name selectors, because each widget-level setStyleSheet restyles its subtree.
        own = f"""
QDialog {{ background-color: {bg}; color: {fg}; }}
QLineEdit#NiInput {{ background-color: {td["surface_input_color"]}; color: {fg}; border: 1px solid {bdr};
    border-radius: 6px; padding: 8px; font-size: 14px; }}
QLineEdit#NiInput:focus {{ border: 1px solid {td["accent_color"]}; }}
QPushButton#NiAction {{ background-color: {td["button_bg_color"]}; color: {fg}; border: 1px solid {bdr};
    border-radius: 6px; padding: 8px 20px; font-size: 14px; font-weight: bold; }}
QPushButton#NiAction:hover {{ background-color: {td["surface_hover_color"]}; }}
QPushButton#NiAction:pressed {{ background-color: {td["surface_pressed_color"]}; }}
QTextEdit#NiConsole {{ background-color: {td["surface_input_color"]}; color: {fg}; font-family: monospace;
    font-size: 14px; border: 1px solid {bdr}; border-radius: 6px; padding: 10px; }}
"""
        self.input_field.setObjectName("NiInput")
        self.search_btn.setObjectName("NiAction")
        if hasattr(self, "subdomain_btn"):
            self.subdomain_btn.setObjectName("NiAction")
        self.console_output.setObjectName("NiConsole")
        base = own + build_workspace_qss(td)
        if self.location is not None:
            self.location.update_theme(self.theme_data)
        if self.mode == "website":
            from .secondary_windows import polish_window

            polish_window(self, self.theme_data, base=base)
            if self.overview is not None:
                self.overview.set_theme(self.theme_data)
        else:
            apply_stylesheet(self, base)

    def update_theme(self, theme_data: dict):
        self.theme_data = theme_data or {}
        self._apply_theme()

    def _run_subdomain_discovery(self):
        target = self.input_field.text().strip()
        if not target:
            self.subdomain_progress_bar.setFormat("Enter a domain first")
            return
        from laitoxx.features.web_audit.subdomain_discovery import (
            SubdomainDiscoveryConfig,
            discover_subdomains,
        )
        from laitoxx.shared.execution import JobControl

        self._stop_subdomain_discovery()
        self._subdomain_control = JobControl()
        self._subdomain_report = None
        self.subdomain_btn.setEnabled(False)
        self.subdomain_stop_btn.setEnabled(True)
        self.subdomain_export_btn.setEnabled(False)
        self.subdomain_graph_btn.setEnabled(False)
        self.subdomain_progress_bar.setRange(0, 0)
        self.subdomain_progress_bar.setFormat("Querying certificate transparency")
        self.subdomain_table.setRowCount(0)
        self.tabs.setCurrentWidget(self.subdomain_tab)
        config = SubdomainDiscoveryConfig(
            resolve_dns=self.subdomain_resolve.isChecked(),
            probe_http=self.subdomain_http.isChecked(),
        )

        control = self._subdomain_control

        def emit(name, value):
            if self._closed or self._subdomain_control is not control:
                return
            try:
                getattr(self, name).emit(value)
            except RuntimeError:
                pass

        def worker():
            try:
                report = discover_subdomains(
                    target,
                    config=config,
                    progress=lambda event: emit("subdomain_progress", event),
                    control=control,
                )
                emit("subdomain_ready", report)
            except Exception as exc:
                emit("subdomain_failed", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _stop_subdomain_discovery(self):
        if self._subdomain_control is not None:
            self._subdomain_control.cancel()

    def _on_subdomain_progress(self, event):
        if self._closed:
            return
        if event.total > 0:
            self.subdomain_progress_bar.setRange(0, event.total)
            self.subdomain_progress_bar.setValue(event.completed)
            self.subdomain_progress_bar.setFormat(
                f"{event.phase}: {event.completed}/{event.total} {event.item}".strip()
            )
        else:
            self.subdomain_progress_bar.setRange(0, 0)
            self.subdomain_progress_bar.setFormat(event.message or event.phase)

    def _on_subdomain_ready(self, report):
        if self._closed:
            return
        self._subdomain_report = report
        self.subdomain_btn.setEnabled(True)
        self.subdomain_stop_btn.setEnabled(False)
        self.subdomain_export_btn.setEnabled(bool(report.records))
        self.subdomain_graph_btn.setEnabled(bool(report.records))
        self.subdomain_progress_bar.setRange(0, max(1, len(report.records)))
        self.subdomain_progress_bar.setValue(len(report.records))
        status = "Cancelled" if report.cancelled else "Complete"
        if report.issues:
            status = f"{status} with provider issue: {report.issues[0].message[:80]}"
        self.subdomain_progress_bar.setFormat(f"{status}: {len(report.records)} discovered")
        self._populate_subdomain_table()

    def _on_subdomain_failed(self, message):
        if self._closed:
            return
        self.subdomain_btn.setEnabled(True)
        self.subdomain_stop_btn.setEnabled(False)
        self.subdomain_progress_bar.setRange(0, 1)
        self.subdomain_progress_bar.setValue(0)
        self.subdomain_progress_bar.setFormat(f"Error: {message[:100]}")

    def _record_matches_subdomain_filter(self, record) -> bool:
        selected = self.subdomain_filter.currentData()
        if selected == "resolved":
            return record.resolves
        if selected == "http":
            return record.http_status is not None
        if selected == "wildcard":
            return record.wildcard_observed
        return True

    def _populate_subdomain_table(self):
        if self._subdomain_report is None:
            return
        records = [record for record in self._subdomain_report.records if self._record_matches_subdomain_filter(record)]
        self.subdomain_table.setSortingEnabled(False)
        self.subdomain_table.setRowCount(len(records))
        for row, record in enumerate(records):
            values = (
                record.hostname,
                "Yes" if record.resolves else "No",
                ", ".join(record.ipv4),
                ", ".join(record.ipv6),
                ", ".join(record.cname),
                str(record.http_status or ""),
                ", ".join(record.sources),
            )
            for column, value in enumerate(values):
                self.subdomain_table.setItem(row, column, QTableWidgetItem(value))
        self.subdomain_table.setSortingEnabled(True)
        self.subdomain_table.resizeColumnsToContents()

    def _filter_subdomains(self):
        self._populate_subdomain_table()

    def _export_subdomains(self):
        if self._subdomain_report is None:
            return
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Subdomains",
            f"{self._subdomain_report.domain}_subdomains.json",
            "JSON (*.json);;CSV (*.csv)",
        )
        if not path:
            return
        from laitoxx.shared.report_export import write_csv_rows, write_json_report

        if selected_filter.startswith("CSV") or path.casefold().endswith(".csv"):
            rows = []
            for record in self._subdomain_report.records:
                row = record.to_dict()
                for field_name in ("ipv4", "ipv6", "cname", "sources"):
                    row[field_name] = "; ".join(row[field_name])
                rows.append(row)
            write_csv_rows(
                path,
                ["hostname", "resolves", "ipv4", "ipv6", "cname", "http_url", "http_status", "sources", "error"],
                rows,
            )
        else:
            write_json_report(path, self._subdomain_report.to_dict())

    def _open_subdomain_graph(self):
        if self._subdomain_report is None:
            return
        from laitoxx.features.web_audit.subdomain_discovery import SubdomainDiscoveryReport
        from laitoxx.features.web_audit.subdomain_graph import build_subdomain_graph
        from laitoxx.interfaces.gui.graph_editor import GraphEditorWindow

        selected_rows = {index.row() for index in self.subdomain_table.selectedIndexes()}
        selected_hosts = {
            self.subdomain_table.item(row, 0).text()
            for row in selected_rows
            if self.subdomain_table.item(row, 0) is not None
        }
        records = (
            [record for record in self._subdomain_report.records if record.hostname in selected_hosts]
            if selected_hosts
            else [record for record in self._subdomain_report.records if self._record_matches_subdomain_filter(record)]
        )
        if len(records) > 300:
            answer = QMessageBox.question(
                self,
                "Open Graph",
                "The current result contains more than 300 subdomains. Open a graph with the first 300?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            records = records[:300]
        graph_report = SubdomainDiscoveryReport(
            domain=self._subdomain_report.domain,
            records=records,
            issues=self._subdomain_report.issues,
            cached=self._subdomain_report.cached,
        )
        editor = GraphEditorWindow(self, theme_data=self.theme_data)
        editor._graph = build_subdomain_graph(graph_report)
        editor._graph_name_edit.setText(editor._graph.name)
        QTimer.singleShot(150, editor._refresh_all)
        editor.exec()

    def _load_empty_map(self, lat=20.0, lon=0.0, zoom=2, marker_text=None, target_ip=""):
        if self.location is None:
            return
        if not lat or not lon or (lat, lon) == (20.0, 0.0):
            self._shown_point = None
            self.location.cancel()
            self.location.map.clear_focus()
            self.location.map.clear_area()
            self.location.map.set_info(None)
            self.location.map.set_layers([])
            self.location.status.setText(marker_text or translator.get("ni_waiting"))
            return
        point = (round(float(lat), 4), round(float(lon), 4))
        if getattr(self, "_shown_point", None) == point:
            return
        self._shown_point = point
        self.location.show_location(
            float(lat), float(lon), marker_text or target_ip or "",
            details=target_ip, country_code=getattr(self, "country_code", ""), zoom=max(13, int(zoom) + 4),
        )

    def _on_osint_data_ready(self, data):
        if self._closed or data.get("generation") is not self._osint_cancel:
            return
        self.wloc_data = data.get("wloc_data", [])
        if hasattr(self, "progress_bar"):
            self.progress_bar.setVisible(False)
        if self.location is None:
            return
        pins = [
            {"role": "wifi", "name": item.get("mac", ""), "latitude": item["lat"], "longitude": item["lon"]}
            for item in self.wloc_data
            if item.get("lat") is not None and item.get("lon") is not None
        ]
        self.location.set_pins(pins, fit=False)
