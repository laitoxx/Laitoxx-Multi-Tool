from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QSplitter, QVBoxLayout, QWidget

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.contact_lookup.presentation import reason_text

from .leakosint_web_map import LeakWebMap
from .vector_icons import icon_color


def text_label(value=""):
    label = QLabel(value)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class PhoneOverviewPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.profile = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter()
        left = QFrame()
        left.setObjectName("MetricCard")
        layout = QVBoxLayout(left)
        self.title = text_label(translator.get("phone_overview"))
        self.title.setObjectName("SectionLabel")
        layout.addWidget(self.title)
        form = QFormLayout()
        self.fields = {}
        for key in ("country", "region", "city", "type", "carrier", "currency", "time", "weather"):
            self.fields[key] = text_label(translator.get("phone_unknown"))
            form.addRow(translator.get("phone_" + key), self.fields[key])
        layout.addLayout(form)
        self.note = text_label(translator.get("phone_location_note"))
        self.note.setObjectName("Muted")
        layout.addWidget(self.note)
        self.issue = text_label()
        self.issue.setObjectName("Muted")
        layout.addWidget(self.issue)
        self.issue.hide()
        self.leak_box = QFrame()
        self.leak_box.setObjectName("LeakOverview")
        self.leak_layout = QVBoxLayout(self.leak_box)
        self.leak_layout.setContentsMargins(0, 6, 0, 0)
        self.leak_layout.setSpacing(4)
        self.leak_box.hide()
        layout.addWidget(self.leak_box)
        layout.addStretch()
        from PyQt6.QtWidgets import QScrollArea

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        left_scroll.setWidget(left)
        splitter.addWidget(left_scroll)
        right = QWidget()
        map_layout = QVBoxLayout(right)
        map_layout.setContentsMargins(0, 0, 0, 0)
        self.map = LeakWebMap()
        self.map.placeholder_key = "phone_map_waiting"
        map_layout.addWidget(self.map, 1)
        controls = QHBoxLayout()
        self.legend = {}
        for role in ("region", "city", "leak"):
            label = text_label(translator.get("phone_" + role))
            self.legend[role] = label
            controls.addWidget(label)
        controls.addStretch()
        fit = QPushButton(translator.get("phone_fit"))
        fit.clicked.connect(self.map.fit_area)
        controls.addWidget(fit)
        map_layout.addLayout(controls)
        self.credit = QLabel()
        self.credit.setOpenExternalLinks(True)
        self.credit.setObjectName("Muted")
        map_layout.addWidget(self.credit)
        # I show map attribution inside the map itself, so this label stays hidden.
        self.credit.hide()
        splitter.addWidget(right)
        splitter.setSizes([420, 660])
        root.addWidget(splitter)
        self.setMinimumHeight(315)
        self.clock = QTimer(self)
        self.clock.setInterval(60000)
        self.clock.setTimerType(Qt.TimerType.VeryCoarseTimer)
        self.clock.timeout.connect(self._update_time)
        self.leak_layers = []
        self.legend["leak"].hide()

    def clear(self):
        self.profile = {}
        self.title.setText(translator.get("phone_overview"))
        for field in self.fields.values():
            field.setText(translator.get("phone_unknown"))
        self.issue.hide()
        self.leak_layers = []
        self.set_leak_summary(None)
        self.map.set_layers([])
        self.clock.stop()

    def populate(self, profile):
        self.profile = profile
        unknown = translator.get("phone_unknown")
        self.title.setText(profile.get("international") or profile.get("query", ""))
        values = {
            "country": profile.get("country"), "region": profile.get("region") or profile.get("area"),
            "city": profile.get("city"), "type": translator.get("phone_type_" + profile.get("number_type", "other")),
            "carrier": profile.get("carrier"),
            "currency": ", ".join(f"{item['code']} ({item['name']})" for item in profile.get("currencies", [])),
        }
        weather = profile.get("weather") or {}
        if weather.get("temperature") is not None:
            scope = translator.get("phone_weather_" + profile.get("weather_scope", "region"))
            values["weather"] = f"{weather['temperature']} °C; {weather.get('wind', '?')} km/h. {scope}"
        else:
            values["weather"] = ""
        for key, value in values.items():
            self.fields[key].setText(str(value or unknown))
        self.map.set_layers(profile.get("layers", []) + self.leak_layers)
        issues = [item.get("source", "") + ": " + (translator.get("phone_area_unresolved") if item.get("reason") == "area_not_resolved" else reason_text(item.get("reason", ""))) for item in profile.get("issues", [])]
        if not profile.get("valid", True):
            issues.insert(0, translator.get("phone_invalid"))
        self.issue.setText("\n".join(issues))
        self.issue.setVisible(bool(issues))
        self._update_time()
        if self.isVisible():
            self.clock.start()

    def add_leak_layer(self, layer):
        point = (layer.get("latitude"), layer.get("longitude"))
        self.leak_layers = [item for item in self.leak_layers if (item.get("latitude"), item.get("longitude")) != point]
        self.leak_layers.append(layer)
        self.legend["leak"].show()
        self.map.set_layers(self.profile.get("layers", []) + self.leak_layers)

    def clear_leak_layers(self):
        self.leak_layers = []
        self.legend["leak"].hide()
        self.map.set_layers(self.profile.get("layers", []))

    def set_leak_summary(self, report):
        while self.leak_layout.count():
            item = self.leak_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if report is None or not report.found:
            self.leak_box.hide()
            return
        from .leakosint_panel import IconLabel

        title = text_label(translator.get("phone_leak_title", databases=len(report.databases)))
        title.setObjectName("SectionLabel")
        self.leak_layout.addWidget(title)
        theme = self.map.theme
        rows = (
            ("names", "user", theme["accent_color"], 3),
            ("birthdays", "calendar", theme["text_secondary_color"], 2),
            ("emails", "mail", theme["accent_color"], 3),
            ("cities", "ip-pin", theme["warning_color"], 3),
            ("social", "link", theme["accent_color"], 2),
        )
        for key, icon_name, color, limit in rows:
            values = report.summary.get(key) or []
            if not values:
                continue
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(IconLabel(icon_name, color, 14), 0, Qt.AlignmentFlag.AlignTop)
            shown = ", ".join(value + (f" ×{count}" if count > 1 else "") for value, count in values[:limit])
            if len(values) > limit:
                shown += f" (+{len(values) - limit})"
            label = text_label(shown)
            label.setToolTip(translator.get("lk_sum_" + key))
            row.addWidget(label, 1)
            holder = QWidget()
            holder.setLayout(row)
            self.leak_layout.addWidget(holder)
        self.leak_box.show()

    def _update_time(self):
        zones = self.profile.get("timezones", [])
        local_zone = (self.profile.get("weather") or {}).get("timezone")
        if local_zone:
            zones = [local_zone]
        values = []
        for zone in zones[:4]:
            try:
                values.append(datetime.now(ZoneInfo(zone)).strftime("%d.%m %H:%M") + " " + zone)
            except (ZoneInfoNotFoundError, ValueError, TypeError):
                continue
        if len(zones) > 4:
            values.append(translator.get("phone_multiple_zones"))
        self.fields["time"].setText("\n".join(values) or translator.get("phone_unknown"))

    def update_theme(self, theme):
        self.map.update_theme(theme)
        color = icon_color(self.map.theme["text_secondary_color"]).name()
        self.credit.setText(f'© Esri | <a style="color:{color}" href="https://www.openstreetmap.org/copyright">'
                            f'© OpenStreetMap</a> | <a style="color:{color}" '
                            'href="https://open-meteo.com/">Open-Meteo</a>')
        for role, label in self.legend.items():
            label.setStyleSheet("color: " + icon_color(self.map.colors()[role]).name() + ";")
        self.legend["leak"].setText(translator.get("phone_leak_legend"))

    def showEvent(self, event):
        super().showEvent(event)
        if self.profile:
            self._update_time()
            self.clock.start()

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)
