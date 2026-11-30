from __future__ import annotations

import json
from datetime import datetime

from PyQt6.QtWidgets import QFileDialog, QPushButton

from .photo_geo_case import _t, esc
from .photo_geo_page import MethodPage

LEVEL_TONES = {"bad": "danger", "warn": "warning", "ok": "success", "info": "text_secondary"}
CATEGORY_KEYS = {"photo": "pg_cat_photo", "ai": "pg_cat_ai", "digital_art": "pg_cat_digital_art", "vector": "pg_cat_vector", "insufficient": "pg_cat_insufficient"}


def _finding_text(item: dict) -> str:
    params = dict(item.get("params") or {})
    if item["key"] in {"af_authenticity", "af_model_disagrees"}:
        params["verdict"] = _t(CATEGORY_KEYS.get(params.get("verdict"), "pg_cat_photo"))
    if item["key"] == "af_origin":
        params["source"] = _t("pg_src_" + str(params.get("source", "")))
    try:
        return _t(item["key"], **params)
    except (KeyError, IndexError, ValueError):
        return item["key"]


class AutoPage(MethodPage):
    key = "auto"
    title_key = "pg_auto_title"
    hint_key = "pg_auto_hint"
    icon = "radar"

    def build(self) -> None:
        self.report: dict | None = None
        self.export_button = QPushButton(_t("pg_auto_export"))
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export)
        self.actions.insertWidget(1, self.export_button)
        self.run_button.setText(_t("pg_auto_rerun"))

    def run(self) -> None:
        if not self.case.path:
            self.message(_t("pg_need_image"), "warning")
            return
        from laitoxx.features.utilities.photo_intel.auto import run_auto

        self.export_button.setEnabled(False)
        self.run_job(run_auto, self._done, self.case.path, language=_t("pg_locale_code"), busy_key="pg_auto_running")

    def on_progress(self, value) -> None:
        if isinstance(value, str):
            self.message(_t("pg_auto_step", step=_t("pg_step_" + value)))

    def _done(self, report: dict) -> None:
        self.report = report
        self.export_button.setEnabled(True)
        self._apply_to_case(report)
        self._draw(report)
        self.show_html(self._render(report))

    def _apply_to_case(self, report: dict) -> None:
        facts = report["facts"]
        if (facts.get("screen") or {}).get("is_screenshot"):
            self.workbench.set_banner(_t("pg_banner_screenshot"), "warning", recommended=False)
        elif facts.get("authenticity"):
            self.case.authenticity = facts["authenticity"]
            self.workbench.authenticity_changed(facts["authenticity"])
        statusbar_page = self.workbench.pages.get("statusbar")
        if facts.get("statusbar") and statusbar_page is not None:
            statusbar_page.fill(facts["statusbar"])
        stars_page = self.workbench.pages.get("stars")
        if (facts.get("stars") or {}).get("has_stars") and stars_page is not None:
            stars_page.found(facts["stars"]["count"])
        if facts.get("utc") and facts.get("utc_source") in {"gps", "timezone", "exif_offset"}:
            moment = datetime.fromisoformat(facts["utc"])
            offset = facts.get("zone_offset") if facts.get("utc_source") == "timezone" else facts.get("camera_offset")
            if offset is not None:
                self.case.zone_hours = int(round(offset))
            self.case.moment = moment
            self.case.changed.emit()
        direction = (facts.get("gps") or {}).get("direction")
        horizon = self.workbench.pages.get("horizon")
        if direction is not None and horizon is not None:
            horizon.heading.setValue(int(round(direction)) % 360)

    def _draw(self, report: dict) -> None:
        overlays = []
        for item in report["overlays"]:
            if item["kind"] == "cone":
                overlays.append({"type": "polygon", "points": item["points"], "color": "#29b6f6", "fill": 0.15, "weight": 2,
                                 "label": _t("pg_auto_cone")})
            elif item["kind"] == "shadow":
                overlays.append({"type": "polyline", "points": item["points"], "color": "#ffb300", "weight": 3, "dash": "6 4",
                                 "label": _t("pg_auto_shadow")})
        for item in report.get("nearby", [])[:12]:
            overlays.append({"type": "marker", "center": [item["latitude"], item["longitude"]], "color": "#ab47bc", "radius": 5,
                             "label": esc(item["title"]),
                             "popup": f"<b>{esc(item['title'])}</b><br>{esc(item.get('description', ''))}<br>"
                                      f"<a href='{esc(item['url'])}'>Wikipedia</a> · {item['distance']} m"})
        self.workbench.map.set_overlays(overlays)

    def _render(self, report: dict) -> str:
        counts = report.get("summary") or {}
        chips = " &nbsp; ".join(
            f"<span style='color:{self.color(LEVEL_TONES[level])}; font-weight:700'>● {counts.get(level, 0)} {esc(_t('pg_level_' + level))}</span>"
            for level in ("bad", "warn", "ok", "info")
        )
        parts = [f"<p>{chips}</p>"]
        rows = []
        for item in report["findings"]:
            tone = self.color(LEVEL_TONES.get(item["level"], "text_secondary"))
            rows.append(f"<tr><td style='color:{tone}; padding-right:8px; vertical-align:top'>●</td><td>{esc(_finding_text(item))}</td></tr>")
        parts.append(f"<p style='margin:10px 0 4px 0; font-weight:700; color:{self.color('accent')}'>{esc(_t('pg_auto_findings'))}</p>"
                     f"<table>{''.join(rows) or esc(_t('pg_none'))}</table>")
        facts = report["facts"]
        rows = []
        if facts.get("camera"):
            rows.append((_t("pg_auth_camera"), esc(facts["camera"])))
        statusbar = facts.get("statusbar") or {}
        shown = [statusbar.get("clock"), statusbar.get("date"), statusbar.get("carrier"),
                 f"{statusbar['battery']}%" if statusbar.get("battery") is not None else ""]
        if any(shown):
            rows.append((_t("pg_auto_statusbar"), esc(" · ".join(item for item in shown if item))))
        if (facts.get("stars") or {}).get("has_stars"):
            rows.append((_t("pg_auto_stars"), str(facts["stars"]["count"])))
        if facts.get("utc"):
            rows.append((_t("pg_auto_utc"), esc(facts["utc"][:16].replace("T", " ")) + " GMT · " + esc(_t("pg_time_source_" + facts["utc_source"]))))
        if facts.get("timezone"):
            rows.append((_t("pg_auto_zone"), esc(facts["timezone"])))
        place = facts.get("place") or {}
        if place.get("display_name"):
            rows.append((_t("pg_auto_place"), esc(place["display_name"][:140])))
        sun = facts.get("sun")
        if sun:
            rows.append((_t("pg_sun_elevation"), f"{sun['altitude']}° · {_t('pg_sun_azimuth').lower()} {sun['azimuth']}°"))
        moon = facts.get("moon")
        if moon:
            rows.append((_t("pg_moon_phase"), f"{esc(_t('pg_phase_' + moon['name']))} · {round(moon['fraction'] * 100)}%"))
        weather = facts.get("weather") or {}
        if weather.get("temperature_at_time") is not None:
            snow = weather.get("snow_depth_at_time_m")
            rows.append((_t("pg_auto_weather"), _t("pg_auto_weather_line", temperature=weather["temperature_at_time"],
                                                     cloud=weather.get("cloud_cover_at_time", "?"),
                                                     snow=round((snow or 0) * 100))))
        if facts.get("above_ground") is not None:
            rows.append((_t("pg_auto_height"), _t("pg_auto_height_line", meters=facts["above_ground"], ground=round(facts["ground"]))))
        if rows:
            parts.append(self.section(_t("pg_auto_facts"), rows))
        if report.get("nearby"):
            links = [(f"{item['distance']} m", f"<a href='{esc(item['url'])}'>{esc(item['title'])}</a>") for item in report["nearby"][:6]]
            parts.append(self.section(_t("pg_auto_nearby"), links))
        if report.get("issues"):
            parts.append(f"<p style='color:{self.color('text_secondary')}'>"
                         + esc(_t("pg_auto_issues", steps=", ".join(_t("pg_step_" + item["step"]) for item in report["issues"])))
                         + "</p>")
        if not (facts.get("gps")):
            parts.append(f"<p style='color:{self.color('warning')}'>{esc(_t('pg_auto_no_gps_next'))}</p>")
        return "".join(parts)

    def export(self) -> None:
        if not self.report:
            return
        path, _ = QFileDialog.getSaveFileName(self, _t("pg_auto_export"), "geo_report.json", "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.report, handle, ensure_ascii=False, indent=2, default=str)
