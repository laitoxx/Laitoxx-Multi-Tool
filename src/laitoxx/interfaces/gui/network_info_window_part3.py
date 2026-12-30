# ruff: noqa: F405

from .network_info_window_context import *  # noqa: F403


class NetworkInfoWindowMixin3:
    def _handle_output(self, text: str):
        if self.mode == "website":
            return
        self._raw_output = getattr(self, "_raw_output", "") + text
        colors = resolved_theme(self.theme_data)

        scrollbar = self.console_output.verticalScrollBar()
        was_at_bottom = scrollbar.value() == scrollbar.maximum()


        text = text.replace("\x1b[0m", "")
        lines = text.split("\n")

        for line in lines:
            line = line.strip()
            if not line:
                continue


            if line.startswith("┌─["):
                header = line.replace("┌─[", "").split("]")[0].strip()
                self.console_output.append(
                    f"<br><div style='background-color: {colors['surface_raised_color']}; padding: 5px;'><b><font color='{colors['accent_color']}'>{header}</font></b></div>"
                )
                continue


            if self.mode in ("ip", "mac"):
                if line.startswith("APPLE_WLOC_DATA:"):
                    try:
                        import json

                        wloc_json = line.replace("APPLE_WLOC_DATA:", "")
                        self.wloc_data = json.loads(wloc_json)
                        self._fetch_osint_data_bg()
                    except Exception as e:
                        print("Failed to parse WLOC JSON:", e)
                    continue

                if "Latitude" in line and ":" in line:
                    try:
                        val = line.split(":")[-1].strip()
                        if val and val != "None":
                            self.lat = float(val)
                    except ValueError:
                        pass
                elif "Longitude" in line and ":" in line:
                    try:
                        val = line.split(":")[-1].strip()
                        if val and val != "None":
                            self.lon = float(val)
                            if self.lat != 0.0 and self.lon != 0.0:
                                target_txt = getattr(self, "resolved_ip", self.input_field.text().strip())
                                self._load_empty_map(
                                    self.lat,
                                    self.lon,
                                    zoom=15 if self.mode == "mac" else 11,
                                    marker_text=target_txt,
                                    target_ip=target_txt,
                                )
                    except ValueError:
                        pass


            if line.startswith("│"):
                parts = line.split(":", 1)
                if len(parts) == 2:
                    key = parts[0].replace("│", "").strip()
                    val = parts[1].strip()

                    if key == "IP" and self.mode == "ip":
                        self.resolved_ip = val
                    elif key == "Timezone":
                        self.timezone_id = val.split()[0] if " " in val else val
                        if self.lat != 0.0 and self.lon != 0.0:
                            self._fetch_osint_data_bg()
                    elif key == "Country":
                        match = re.search(r"\((.*?)\)", val)
                        if match:
                            self.country_code = match.group(1)


                    if "Location (Network)" in key and "Avg Ping" in val:
                        self.console_output.append(
                            f"<div style='color: {colors['accent_color']}; font-weight: bold; margin-top: 10px; margin-bottom: 5px;'> Globalping Results:</div>"
                        )
                        continue

                    if "ms" in val and "[" in val and "loss" in val:
                        try:
                            avg_ping, rest = val.split("[")
                            min_max, loss = rest.split("]")
                            avg_ping = avg_ping.strip()
                            min_max = min_max.strip()
                            loss = loss.strip()

                            val_color = colors["success_color"] if re.search(r"(?<!\d)0%", loss) else colors["danger_color"]

                            html_row = f"""<table width="100%" cellspacing="0" cellpadding="4" style="background-color: {colors['surface_raised_color']}; border: 1px solid {colors['border_subtle_color']}; margin-bottom: 3px; border-radius: 4px;">
                                <tr>
                                    <td width="35%" style="color: {colors['accent_color']}; font-weight: bold;">{key}</td>
                                    <td width="20%" style="color: {colors['text_primary_color']};">{avg_ping}</td>
                                    <td width="25%" align="center" style="color: {colors['text_secondary_color']};">[{min_max}]</td>
                                    <td width="20%" align="right" style="color:{val_color}; font-weight: bold;">{loss}</td>
                                </tr>
                            </table>"""
                            self.console_output.append(html_row)
                            continue
                        except Exception:
                            pass

                    if val == "FAILED":
                        html_row = f"""<table width="100%" cellspacing="0" cellpadding="4" style="background-color: {colors['surface_raised_color']}; border: 1px solid {colors['border_subtle_color']}; margin-bottom: 3px; border-radius: 4px;">
                            <tr>
                                <td width="35%" style="color: {colors['accent_color']}; font-weight: bold;">{key}</td>
                                <td width="65%" align="center" style="color: {colors['danger_color']}; font-weight: bold;">FAILED</td>
                            </tr>
                        </table>"""
                        self.console_output.append(html_row)
                        continue


                    val_color = colors["text_primary_color"]
                    self.console_output.append(
                        f"<span style='color: {colors['accent_color']};'><b>{key}</b></span> &nbsp; <span style='color: {val_color};'>{val}</span>"
                    )
                else:
                    self.console_output.append(f"<span style='color: {colors['text_primary_color']};'>{line.replace('│', '').strip()}</span>")
                continue


            if line.startswith("└─") or line.startswith("╔═") or line.startswith("║") or line.startswith("╚═"):
                continue


            self.console_output.append(f"<span style='color: {colors['text_secondary_color']};'>{line}</span>")


        if was_at_bottom:
            scrollbar.setValue(scrollbar.maximum())

    def _on_search_finished(self):
        self.search_btn.setEnabled(True)
        self.console_output.append(f"<br><span style='color: {resolved_theme(self.theme_data)['success_color']};'>[OK] Analysis complete.</span>")


        if self.mode == "website" or getattr(self, "lat", 0.0) == 0.0:
            self.progress_bar.setVisible(False)

    def _build_report(self):
        from laitoxx.app.reporting import data_report

        if self.mode == "website":
            if not self._domain_report:
                return None
            payload = dict(self._domain_report)
            if getattr(self, "_subdomain_report", None) is not None:
                payload["subdomains"] = self._subdomain_report.to_dict()
            return data_report("domain_intel", payload)
        output = getattr(self, "_raw_output", "")
        if not output.strip():
            return None
        payload = {"input": self._report_target, "output": output, "wloc": getattr(self, "wloc_data", None) or []}
        return data_report("check_ip" if self.mode == "ip" else "mac_lookup", payload)

