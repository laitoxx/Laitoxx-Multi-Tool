from __future__ import annotations

from datetime import timedelta

from PyQt6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit, QPushButton, QSpinBox

from laitoxx.features.utilities.photo_intel import astro

from .photo_geo_case import _t, esc
from .photo_geo_page import MethodPage

CURVE_COLORS = ("#ffb300", "#29b6f6", "#ef5350", "#66bb6a")


def _spin(minimum, maximum, value, decimals=1, suffix=""):
    widget = QDoubleSpinBox()
    widget.setRange(minimum, maximum)
    widget.setDecimals(decimals)
    widget.setValue(value)
    if suffix:
        widget.setSuffix(suffix)
    return widget


class SunPage(MethodPage):
    key = "sun"
    title_key = "pg_sun_title"
    hint_key = "pg_sun_hint"
    icon = "clock"

    def build(self) -> None:
        self.mode = QComboBox()
        self.mode.addItem(_t("pg_sun_mode_shadow"), "shadow")
        self.mode.addItem(_t("pg_sun_mode_angle"), "angle")
        self.height = _spin(0.01, 1000, 1.8, 2, " m")
        self.shadow = _spin(0.01, 5000, 2.4, 2, " m")
        self.elevation = _spin(0, 90, 35, 1, "°")
        self.direction = _spin(-1, 360, -1, 0, "°")
        self.direction.setSpecialValueText(_t("pg_unknown"))
        self.offset_minutes = QSpinBox()
        self.offset_minutes.setRange(-24 * 60, 24 * 60)
        self.offset_minutes.setSuffix(" min")
        self.form.addRow(_t("pg_sun_mode"), self.mode)
        self.form.addRow(_t("pg_sun_object"), self.height)
        self.form.addRow(_t("pg_sun_shadow"), self.shadow)
        self.form.addRow(_t("pg_sun_elevation"), self.elevation)
        self.form.addRow(_t("pg_sun_direction"), self.direction)
        self.form.addRow(_t("pg_sun_time_shift"), self.offset_minutes)
        self.add_button = QPushButton(_t("pg_sun_add"))
        self.add_button.clicked.connect(lambda: self.run(keep=True))
        self.clear_button = QPushButton(_t("pg_clear_map"))
        self.clear_button.clicked.connect(self.clear)
        self.actions.insertWidget(1, self.add_button)
        self.actions.insertWidget(2, self.clear_button)
        self.measurements: list[dict] = []

    def clear(self) -> None:
        self.measurements = []
        self.workbench.map.set_overlays([])
        self.output.clear()

    def run(self, keep: bool = False) -> None:
        if not self.need_time():
            return
        moment = self.case.moment + timedelta(minutes=self.offset_minutes.value())
        if self.mode.currentData() == "shadow":
            elevation = astro.elevation_from_shadow(self.height.value(), self.shadow.value())
        else:
            elevation = self.elevation.value()
        if not keep:
            self.measurements = []
        direction = self.direction.value()
        self.measurements.append({"moment": moment, "elevation": elevation, "direction": direction if direction >= 0 else None})
        self.measurements = self.measurements[-4:]
        overlays = []
        rows = []
        for index, item in enumerate(self.measurements):
            color = CURVE_COLORS[index % len(CURVE_COLORS)]
            curves = astro.sun_altitude_curves(item["moment"], item["elevation"])
            label = _t("pg_sun_curve_label", number=index + 1, elevation=f"{item['elevation']:.1f}",
                       time=item["moment"].strftime("%Y-%m-%d %H:%M UTC"))
            for curve in curves:
                overlays.append({"type": "polyline", "points": curve, "color": color, "weight": 3, "label": label})
            matches = []
            if item["direction"] is not None:
                matches = astro.filter_by_azimuth(curves, item["moment"], (item["direction"] + 180) % 360, 8)
                for lat, lon in matches[::3]:
                    overlays.append({"type": "marker", "center": [lat, lon], "color": color, "radius": 5,
                                     "label": _t("pg_sun_direction_match")})
            subsolar = astro.subsolar_point(item["moment"])
            overlays.append({"type": "marker", "center": list(subsolar), "color": "#fff176", "radius": 7,
                             "label": _t("pg_sun_subsolar")})
            rows.append((f"#{index + 1}", esc(label) + (f" · {_t('pg_sun_matches', count=len(matches))}" if item["direction"] is not None else "")))
        self.workbench.map.set_overlays(overlays, fit=not self.case.has_point)
        body = self.section(_t("pg_sun_curves"), rows)
        if self.case.has_point:
            position = astro.sun_position(self.measurements[-1]["moment"], *self.case.point)
            ratio = position["shadow_ratio"]
            body += self.section(_t("pg_sun_at_point"), [
                (_t("pg_sun_elevation"), f"{position['altitude']:.1f}°"),
                (_t("pg_sun_azimuth"), f"{position['azimuth']:.1f}°"),
                (_t("pg_sun_expected_shadow"), f"{ratio:.2f} × {_t('pg_sun_height_unit')}" if ratio else _t("pg_sun_below")),
                (_t("pg_sun_shadow_direction"), f"{position['shadow_azimuth']:.0f}°"),
            ])
        self.show_html(body)


class MoonPage(MethodPage):
    key = "moon"
    title_key = "pg_moon_title"
    hint_key = "pg_moon_hint"
    icon = "star"

    def build(self) -> None:
        self.fraction = _spin(0, 100, 50, 0, " %")
        self.trend = QComboBox()
        self.trend.addItem(_t("pg_moon_any"), None)
        self.trend.addItem(_t("pg_moon_waxing"), True)
        self.trend.addItem(_t("pg_moon_waning"), False)
        self.days = QSpinBox()
        self.days.setRange(7, 1500)
        self.days.setValue(120)
        self.days.setSuffix(" d")
        self.tilt = _spin(-181, 180, -181, 0, "°")
        self.tilt.setSpecialValueText(_t("pg_unknown"))
        self.form.addRow(_t("pg_moon_fraction"), self.fraction)
        self.form.addRow(_t("pg_moon_trend"), self.trend)
        self.form.addRow(_t("pg_moon_range"), self.days)
        self.form.addRow(_t("pg_moon_tilt"), self.tilt)

    def run(self) -> None:
        from datetime import UTC, datetime

        body = ""
        moment = self.case.moment
        if moment is not None and self.case.has_point:
            position = astro.moon_position(moment, *self.case.point)
            body += self.section(_t("pg_moon_at_photo"), [
                (_t("pg_moon_phase"), f"{_t('pg_phase_' + position['name'])} · {position['fraction'] * 100:.0f}%"),
                (_t("pg_moon_altitude"), f"{position['altitude']:.1f}°"),
                (_t("pg_sun_azimuth"), f"{position['azimuth']:.1f}°"),
                (_t("pg_moon_tilt_expected"), f"{position['bright_limb_tilt']:.0f}°"),
            ])
        elif moment is not None:
            illumination = astro.moon_illumination(moment)
            body += self.section(_t("pg_moon_at_photo"), [
                (_t("pg_moon_phase"), f"{_t('pg_phase_' + illumination['name'])} · {illumination['fraction'] * 100:.0f}%"),
            ])
        center = moment or datetime.now(UTC)
        start = center - timedelta(days=self.days.value() // 2)
        dates = astro.dates_with_phase(self.fraction.value() / 100, self.trend.currentData(), start, self.days.value())
        groups: list[list[dict]] = []
        for row in dates:
            if groups and (datetime.fromisoformat(row["date"]) - datetime.fromisoformat(groups[-1][-1]["date"])).days <= 1:
                groups[-1].append(row)
            else:
                groups.append([row])
        ranges = [(f"{group[0]['date']} … {group[-1]['date']}", _t("pg_phase_" + group[len(group) // 2]["name"])) for group in groups]
        body += self.section(_t("pg_moon_dates", days=self.days.value()), ranges or [(_t("pg_none"), "")])
        if self.tilt.value() > -181 and moment is not None:
            longitude = self.case.longitude if self.case.has_point else 0.0
            latitudes = astro.latitude_from_tilt(moment, longitude, self.tilt.value())
            if latitudes:
                body += self.section(_t("pg_moon_lat_band"), [(_t("pg_latitude"), f"{min(latitudes):.1f}° … {max(latitudes):.1f}°")])
                overlays = [{"type": "polyline", "points": [[lat, -180], [lat, 180]], "color": "#b39ddb", "weight": 1, "dash": "4 6"}
                            for lat in (min(latitudes), max(latitudes))]
                self.workbench.map.set_overlays(overlays)
            else:
                body += f"<p style='color:{self.color('warning')}'>{esc(_t('pg_moon_no_band'))}</p>"
        self.show_html(body)


class StarsPage(MethodPage):
    key = "stars"
    title_key = "pg_stars_title"
    hint_key = "pg_stars_hint"
    icon = "radar"

    def build(self) -> None:
        from laitoxx.features.utilities.photo_intel.plate_solve import astrometry_key

        self.key_field = QLineEdit(astrometry_key())
        self.key_field.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_field.setPlaceholderText(_t("pg_stars_key_hint"))
        self.consent = QCheckBox(_t("pg_stars_consent"))
        self.form.addRow(_t("pg_stars_key"), self.key_field)
        self.form.addRow("", self.consent)

    def found(self, count: int) -> None:
        if self.worker is None:
            self.message(_t("pg_stars_found", count=count), "success")

    def run(self) -> None:
        from laitoxx.features.utilities.photo_intel.plate_solve import save_astrometry_key, solve

        key = self.key_field.text().strip()
        if not key:
            self.message(_t("pg_stars_need_key"), "warning")
            return
        if not self.consent.isChecked():
            self.message(_t("pg_stars_need_consent"), "warning")
            return
        save_astrometry_key(key)
        self.run_job(solve, self._done, self.case.image, key=key, busy_key="pg_stars_uploading")

    def _done(self, result: dict) -> None:
        from laitoxx.features.utilities.photo_intel.plate_solve import visibility_band

        calibration = result["calibration"]
        body = self.section(_t("pg_stars_solution"), [
            ("RA / Dec", f"{calibration.get('ra', 0):.4f}° / {calibration.get('dec', 0):.4f}°"),
            (_t("pg_stars_radius"), f"{calibration.get('radius', 0):.2f}°"),
            (_t("pg_stars_orientation"), f"{calibration.get('orientation', 0):.1f}°"),
            (_t("pg_stars_scale"), f"{calibration.get('pixscale', 0):.2f} ″/px"),
            (_t("pg_stars_objects"), esc(", ".join(result.get("objects", [])[:12]))),
            ("astrometry.net", f"<a href='{esc(result['url'])}'>{esc(result['url'])}</a>"),
        ])
        if self.case.moment is not None:
            band = visibility_band(calibration["ra"], calibration["dec"], self.case.moment)
            overlays = [{"type": "polyline", "points": curve, "color": "#29b6f6", "weight": 2, "label": _t("pg_stars_curve_20")}
                        for curve in band["curves"]]
            overlays += [{"type": "polyline", "points": curve, "color": "#66bb6a", "weight": 3, "label": _t("pg_stars_curve_60")}
                         for curve in band["high_curves"]]
            self.workbench.map.set_overlays(overlays, fit=True)
            low, high = band["latitude_range"]
            body += self.section(_t("pg_stars_band"), [(_t("pg_latitude"), f"{low}° … {high}°")])
        else:
            body += f"<p style='color:{self.color('warning')}'>{esc(_t('pg_stars_need_time_for_band'))}</p>"
        self.show_html(body)
