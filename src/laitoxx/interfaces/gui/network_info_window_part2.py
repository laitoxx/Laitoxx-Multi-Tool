# ruff: noqa: F405

from PyQt6 import sip

from .network_info_window_context import *  # noqa: F403
from .worker_task import WorkerTask


class NetworkInfoWindowMixin2:
    def _fetch_osint_data_bg(self):
        self._osint_cancel.set()
        self._osint_cancel = cancel = threading.Event()
        lat, lon, mode = self.lat, self.lon, self.mode
        wloc_data = list(getattr(self, "wloc_data", []))

        def worker():
            data = {"generation": cancel, "wloc_data": wloc_data}
            if mode == "ip" and lat and lon:
                data["wloc_data"] = self._nearby_wifi(lat, lon, cancel) or wloc_data
            if not cancel.is_set():
                try:
                    self.osint_data_ready.emit(data)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _nearby_wifi(lat, lon, cancel):
        import requests

        try:
            bbox = f"{lon - 0.005},{lat - 0.005},{lon + 0.005},{lat + 0.005}"
            response = requests.get(f"https://api.openwifimap.net/view_nodes_spatial?bbox={bbox}", timeout=5)
            if response.status_code != 200:
                return []
            pool = []
            for row in response.json().get("rows", []):
                clean = str(row.get("id", "")).lower().replace(":", "").strip()
                if len(clean) != 12:
                    continue
                try:
                    base = int(clean, 16)
                except ValueError:
                    continue
                for offset in (-1, 0, 1, 2, 3, 4):
                    value = f"{base + offset:012x}"
                    pool.append(":".join(value[i : i + 2] for i in range(0, 12, 2)))
            if not pool:
                return []
            import os

            import urllib3

            from laitoxx.features.network.mac_lookup import query_apple_wloc

            urllib3.disable_warnings()
            os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            for bssid in pool[:10]:
                if cancel.is_set():
                    return []
                locations = query_apple_wloc(bssid)
                if locations and len(locations) > 1:
                    return [{"mac": key, "lat": value[0], "lon": value[1]} for key, value in locations.items()]
        except Exception as error:
            logging.warning("Wi-Fi neighbourhood lookup failed: %s", error)
        return []

    def run_search(self):
        target = self.input_field.text().strip()
        if not target:
            return

        self.progress_bar.setVisible(True)
        self._raw_output = ""
        self._report_target = target
        self.console_output.clear()
        self.console_output.append(f"Starting analysis for {target}...\n")
        self.search_btn.setEnabled(False)
        self._load_empty_map(marker_text=f"Locating {target}...")


        self._cancel_background()
        self._closed = False

        if self.mode == "ip":
            from laitoxx.features.network.ip_info import get_ip

            func = get_ip
            input_data = {"ip": target}
        elif self.mode == "mac":
            from laitoxx.features.network.mac_lookup import search_mac_address

            func = search_mac_address
            input_data = {"mac": target}
        else:
            from laitoxx.features.web_audit.domain_intelligence import domain_intelligence

            self._domain_report = None
            self.copy_report_btn.setEnabled(False)
            self.export_report_btn.setEnabled(False)
            self.overview.show_loading(target)
            self.tabs.setCurrentWidget(self.overview_tab)
            signal = self.domain_report_ready

            def func(value=None):
                report = domain_intelligence(value)
                try:
                    signal.emit(report)
                except RuntimeError:
                    pass
                return report

            input_data = target

        self._worker = Worker(func, input_data)
        self._search_task = WorkerTask(
            self, self._worker, result=self._on_search_finished,
            error=self._on_search_error, update=self._handle_output,
        )
        self._worker_thread = self._search_task.thread

    def _on_search_error(self, message):
        self.console_output.append(f"\n[ERROR] {message}")
        if self.overview is not None:
            self.overview.show_placeholder(f"[ERROR] {message}")

    def _on_domain_report(self, report):
        if self._closed or self.overview is None:
            return
        self._domain_report = report
        self.overview.show_report(report)
        self.console_output.setPlainText(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        self.copy_report_btn.setEnabled(True)
        self.export_report_btn.setEnabled(True)

    def _copy_domain_report(self):
        if self._domain_report is None:
            return
        from PyQt6.QtWidgets import QApplication

        QApplication.clipboard().setText(json.dumps(self._domain_report, ensure_ascii=False, indent=2, default=str))

    def _export_domain_report(self):
        if self._domain_report is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            translator.get("di_export"),
            f"{self._domain_report.get('domain', 'domain')}_intelligence.json",
            "JSON (*.json)",
        )
        if path:
            from laitoxx.shared.report_export import write_json_report

            write_json_report(path, self._domain_report)

    def _cancel_background(self, *_):
        self._closed = True
        self._osint_cancel.set()
        self._stop_subdomain_discovery()
        if self._search_task is not None and not sip.isdeleted(self._search_task):
            self._search_task.cancel()
        self._search_task = self._worker_thread = self._worker = None

    def closeEvent(self, event):
        self._cancel_background()
        if self.location is not None:
            self.location.stop()
        super().closeEvent(event)
