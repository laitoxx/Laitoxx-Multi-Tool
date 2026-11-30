from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QSpinBox

from .photo_geo_case import _t, esc
from .photo_geo_page import MethodPage


class SatellitesPage(MethodPage):
    key = "satellites"
    title_key = "pg_sat_title"
    hint_key = "pg_sat_hint"
    icon = "activity"

    def build(self) -> None:
        self.window = QSpinBox()
        self.window.setRange(2, 90)
        self.window.setValue(20)
        self.window.setSuffix(" min")
        self.starlink = QCheckBox(_t("pg_sat_starlink"))
        self.starlink.setChecked(True)
        self.form.addRow(_t("pg_sat_window"), self.window)
        self.form.addRow("", self.starlink)

    def run(self) -> None:
        if not self.need_time():
            return
        from laitoxx.features.utilities.photo_intel import satellites

        point = self.case.point
        moment = self.case.moment
        minutes = self.window.value()
        with_starlink = self.starlink.isChecked()

        def job():
            result = {"tracks": [], "passes": None, "issues": []}
            try:
                result["tracks"] = satellites.ground_tracks(moment, minutes=min(minutes, 15), include_recent_starlink=with_starlink)
            except Exception as error:
                result["issues"].append(str(error)[:200])
                result["tracks"] = satellites.ground_tracks(moment, minutes=min(minutes, 15), include_recent_starlink=False)
            if point is not None:
                try:
                    result["passes"] = satellites.visible_passes(*point, moment, window_minutes=minutes,
                                                                 starlink_launches=4 if with_starlink else 0)
                except Exception as error:
                    result["issues"].append(str(error)[:200])
                    result["passes"] = satellites.visible_passes(*point, moment, window_minutes=minutes, starlink_launches=0)
            return result

        self.run_job(job, self._done)

    def _done(self, result: dict) -> None:
        overlays = []
        rows = []
        for index, track in enumerate(result["tracks"]):
            color = "#ffb300" if track["name"].startswith("ISS") else ("#29b6f6", "#ab47bc", "#26a69a", "#ef5350")[index % 4]
            points = track["points"]
            segment = [points[0]]
            for previous, current in zip(points, points[1:], strict=False):
                if abs(current[1] - previous[1]) > 180:
                    overlays.append({"type": "polyline", "points": segment, "color": color, "weight": 3, "label": track["name"]})
                    segment = []
                segment.append(current)
            overlays.append({"type": "polyline", "points": segment, "color": color, "weight": 3, "label": track["name"]})
            overlays.append({"type": "circle", "center": list(track["center"]), "radius": track["footprint_km"] * 1000,
                             "color": color, "fill": 0.06, "weight": 1, "dash": "5 6",
                             "label": _t("pg_sat_footprint", name=track["name"])})
            rows.append((esc(track["name"]), _t("pg_sat_track_row", altitude=track["altitude_km"], radius=track["footprint_km"],
                                                age=abs(track["tle_age_days"]))))
        self.workbench.map.set_overlays(overlays, fit=not self.case.has_point)
        body = self.section(_t("pg_sat_tracks"), rows or [(_t("pg_none"), "")])
        stale = max((abs(track["tle_age_days"]) for track in result["tracks"]), default=0)
        if stale > 14:
            body = f"<p style='font-weight:700; color:{self.color('danger')}'>{esc(_t('pg_sat_stale', days=round(stale)))}</p>" + body
        passes = result.get("passes")
        if passes is not None:
            visible = [item for item in passes["passes"] if item["naked_eye"]][:12]
            pass_rows = [(esc(item["name"]), _t("pg_sat_pass_row", elevation=item["max_elevation"], time=item["max_time"][11:16],
                                                azimuth=item["max_azimuth"])) for item in visible]
            body += self.section(_t("pg_sat_visible", count=len(visible)), pass_rows or [(_t("pg_none"), "")])
            if not passes["observer_dark"]:
                body += f"<p style='color:{self.color('warning')}'>{esc(_t('pg_sat_daylight'))}</p>"
        for issue in result.get("issues", []):
            body += f"<p style='color:{self.color('warning')}'>{esc(issue)}</p>"
        self.show_html(body)
