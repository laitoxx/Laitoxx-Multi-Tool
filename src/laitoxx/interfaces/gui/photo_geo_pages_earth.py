from __future__ import annotations

from datetime import UTC

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QDoubleSpinBox, QLabel, QSlider, QSpinBox

from laitoxx.features.utilities.photo_intel import environment

from .photo_geo_case import _t, esc
from .photo_geo_page import MethodPage

COMPASS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")


def compass_name(degrees: float) -> str:
    return COMPASS[int((degrees % 360) / 22.5 + 0.5) % 16]


def _days_spin(value: int, maximum: int = 45) -> QSpinBox:
    widget = QSpinBox()
    widget.setRange(0, maximum)
    widget.setValue(value)
    widget.setPrefix("± ")
    widget.setSuffix(" d")
    return widget


class WeatherPage(MethodPage):
    key = "weather"
    title_key = "pg_weather_title"
    hint_key = "pg_weather_hint"
    icon = "cloud"

    def build(self) -> None:
        self.layer = QComboBox()
        self.layer.addItem(_t("pg_weather_layer_none"), "")
        self.layer.addItem(_t("pg_weather_layer_terra"), "truecolor")
        self.layer.addItem(_t("pg_weather_layer_aqua"), "truecolor_aqua")
        self.layer.addItem(_t("pg_weather_layer_viirs"), "viirs")
        self.layer.addItem(_t("pg_weather_layer_snow"), "snow")
        self.layer.currentIndexChanged.connect(self._apply_layer)
        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(10, 100)
        self.opacity.setValue(75)
        self.opacity.valueChanged.connect(lambda value: self.workbench.map.set_tile_opacity(value / 100))
        self.form.addRow(_t("pg_weather_layer"), self.layer)
        self.form.addRow(_t("pg_weather_opacity"), self.opacity)

    def _apply_layer(self) -> None:
        kind = self.layer.currentData()
        if not kind:
            self.workbench.map.set_tile_overlay(None)
            return
        if not self.need_time():
            return
        spec = environment.gibs_layer(kind, self.case.moment.date())
        spec["opacity"] = self.opacity.value() / 100
        self.workbench.map.set_tile_overlay(spec)
        if self.case.has_point:
            self.workbench.map.set_focus(*self.case.point, "", zoom=8)

    def run(self) -> None:
        if not (self.need_point() and self.need_time()):
            return
        day = self.case.moment.date()
        self.run_job(environment.hourly_weather, self._done, *self.case.point, day, day)

    def _done(self, result: dict) -> None:
        summary = environment.snow_and_clouds(result["rows"], self.case.moment)
        hour = self.case.moment.astimezone(UTC).strftime("%H:00 UTC")
        cloud = summary.get("cloud_cover_at_time")
        snow = summary.get("snow_depth_at_time_m")
        rows = [
            (_t("pg_weather_temperature"), f"{summary.get('temperature_at_time')} °C"),
            (_t("pg_weather_cloud"), f"{cloud}%" if cloud is not None else "-"),
            (_t("pg_weather_precip"), f"{summary.get('precipitation_at_time')} mm"),
            (_t("pg_weather_snow"), f"{snow * 100:.0f} cm" if snow is not None else "-"),
        ]
        body = self.section(_t("pg_weather_at", hour=hour, source=result["source"]), rows)
        notes = []
        if cloud is not None:
            notes.append(_t("pg_weather_clear") if cloud < 25 else _t("pg_weather_overcast") if cloud > 75 else _t("pg_weather_partly"))
        if snow is not None:
            notes.append(_t("pg_weather_has_snow") if snow > 0.01 else _t("pg_weather_no_snow"))
        body += "".join(f"<p>{esc(note)}</p>" for note in notes)
        self.show_html(body)


class WindPage(MethodPage):
    key = "wind"
    title_key = "pg_wind_title"
    hint_key = "pg_wind_hint"
    icon = "activity"

    def build(self) -> None:
        self.direction = QDoubleSpinBox()
        self.direction.setRange(0, 359)
        self.direction.setDecimals(0)
        self.direction.setSuffix("°")
        self.direction_name = QLabel()
        self.direction.valueChanged.connect(lambda value: self.direction_name.setText(compass_name(value)))
        self.direction_name.setText("N")
        self.tolerance = QSpinBox()
        self.tolerance.setRange(10, 90)
        self.tolerance.setValue(35)
        self.tolerance.setSuffix("°")
        self.days = _days_spin(10)
        self.form.addRow(_t("pg_wind_direction"), self.direction)
        self.form.addRow("", self.direction_name)
        self.form.addRow(_t("pg_wind_tolerance"), self.tolerance)
        self.form.addRow(_t("pg_wind_range"), self.days)

    def run(self) -> None:
        if not self.need_point():
            return
        center = self.case.moment.date() if self.case.moment else None
        start, end = environment.date_window(center, self.days.value())
        self.run_job(environment.hourly_weather, self._done, *self.case.point, start, end)

    def _done(self, result: dict) -> None:
        rows = environment.wind_matches(result["rows"], self.direction.value(), self.tolerance.value())
        days = environment.summarize_days(rows)
        good = [day for day in days if day["matches"]]
        table = [(day["date"], _t("pg_wind_day_row", matches=day["matches"], hours=day["hours"])) for day in days]
        body = self.section(_t("pg_wind_days", good=len(good), total=len(days)), table)
        if self.case.moment is not None:
            target = self.case.moment.astimezone(UTC).strftime("%Y-%m-%dT%H:00")
            hit = next((row for row in rows if row["time"] == target), None)
            if hit:
                tone = "success" if hit["match"] else "danger"
                text = _t("pg_wind_at_photo", source=hit.get("wind_direction_10m"), speed=hit.get("wind_speed_10m"),
                          downwind=compass_name(hit["downwind"]), difference=hit["difference"])
                body = f"<p style='font-weight:700; color:{self.color(tone)}'>{esc(text)}</p>" + body
        self.show_html(body)


class TidesPage(MethodPage):
    key = "tides"
    title_key = "pg_tides_title"
    hint_key = "pg_tides_hint"
    icon = "activity"

    def build(self) -> None:
        self.level = QComboBox()
        for key in ("low", "mid", "high"):
            self.level.addItem(_t("pg_tides_" + key), key)
        self.days = _days_spin(2, 15)
        self.form.addRow(_t("pg_tides_level"), self.level)
        self.form.addRow(_t("pg_wind_range"), self.days)

    def run(self) -> None:
        if not self.need_point():
            return
        center = self.case.moment.date() if self.case.moment else None
        start, end = environment.date_window(center, self.days.value())
        self.run_job(environment.sea_levels, self._done, *self.case.point, start, end)

    def _done(self, result: dict) -> None:
        rows = environment.tide_windows(result["rows"], self.level.currentData())
        windows = []
        current = None
        for row in rows:
            if row["match"]:
                current = current or [row["time"], row["time"]]
                current[1] = row["time"]
            elif current:
                windows.append(current)
                current = None
        if current:
            windows.append(current)
        table = [(start[:10], f"{start[11:16]} - {end[11:16]} UTC") for start, end in windows]
        body = self.section(_t("pg_tides_windows", count=len(windows)), table or [(_t("pg_none"), "")])
        if self.case.moment is not None:
            target = self.case.moment.astimezone(UTC).strftime("%Y-%m-%dT%H:00")
            hit = next((row for row in rows if row["time"] == target), None)
            if hit:
                body = self.section(_t("pg_tides_at_photo"), [
                    (_t("pg_tides_height"), f"{hit['sea_level_height_msl']:.2f} m"),
                    (_t("pg_tides_share"), f"{hit['share'] * 100:.0f}%"),
                ]) + body
        self.show_html(body)

