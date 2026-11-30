from __future__ import annotations

import html
import json
import logging

from PyQt6.QtCore import QCoreApplication, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.theme_palette import luminance

from .design_system import resolved_theme
from .vector_icons import icon_color
from .web_map_page import DARK_TILES, LIGHT_TILES, PAGE, SATELLITE_TILES

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except Exception as _error:
    QWebEngineView = None
    logging.warning("PyQt6-WebEngine could not be loaded (%s). Leak map falls back to the native view.", _error)


def _web_engine_ready() -> bool:
    if QWebEngineView is None:
        return False
    if not QCoreApplication.testAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts):
        return False
    return QGuiApplication.platformName() not in {"offscreen", "minimal"}


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


class LeakWebMap(QWidget):
    point_picked = pyqtSignal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._overlays: tuple[list, bool] = ([], False)
        self._tile_overlay: dict | None = None
        self._picking = False
        self.layers: list[dict] = []
        self.theme = resolved_theme({})
        self.placeholder_key = "lk_person_map_hint"
        self._loaded = False
        self._focus: dict | None = None
        self._area: dict | None = None
        self._info: tuple[list, str] = ([], "")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.view = None
        self.native = None
        self._web = _web_engine_ready()
        if not self._web:
            from .phone_area_map import PhoneAreaMap

            self.native = PhoneAreaMap()
            layout.addWidget(self.native)
        self.setMinimumSize(320, 220)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._web and self.view is None:
            # I let the window paint and accept input before the embedded browser starts.
            QTimer.singleShot(150, self._create_view)

    def _create_view(self) -> None:
        if self.view is not None:
            return
        from .managed_web_map import configure_map_view

        self.view = QWebEngineView()
        configure_map_view(self.view)
        self.view.loadFinished.connect(self._on_loaded)
        self.view.titleChanged.connect(self._on_title)
        self.layout().addWidget(self.view)
        self._load_page()

    def _load_page(self) -> None:
        if self.view is None:
            return
        t = self.theme
        dark = luminance(icon_color(t["surface_base_color"]).name()) < 0.4
        replacements = {
            "__BG__": icon_color(t["surface_work_color"]).name(),
            "__PANEL__": icon_color(t["surface_raised_color"]).name(),
            "__TEXT__": icon_color(t["text_primary_color"]).name(),
            "__BORDER__": icon_color(t["border_strong_color"]).name(),
            "__ACCENT__": icon_color(t["accent_color"]).name(),
            "__STROKE__": "#ffffff" if dark else "#1d1d1d",
            "__TILES__": DARK_TILES if dark else LIGHT_TILES,
            "__SAT__": SATELLITE_TILES,
        }
        page = PAGE
        for key, value in replacements.items():
            page = page.replace(key, value)
        self._loaded = False
        self.view.setHtml(page, QUrl("http://localhost"))

    def _on_loaded(self, ok: bool) -> None:
        self._loaded = ok
        if ok:
            self._run("setFocus", self._focus)
            self._run("setArea", self._area)
            self._run("setInfo", *self._info)
            self._push(fit=self._focus is None)
            self._run("setOverlays", self._overlays[0], self._overlays[1])
            self._run("setTileOverlay", self._tile_overlay)
            self._run("setPicking", self._picking)

    def _on_title(self, title: str) -> None:
        if not title.startswith("pick:"):
            return
        try:
            coordinates = title[5:].rsplit(":", 1)[0]
            latitude, longitude = (float(part) for part in coordinates.split(","))
        except ValueError:
            return
        self.point_picked.emit(latitude, longitude)

    def set_overlays(self, items: list[dict], *, fit: bool = False) -> None:
        self._overlays = (list(items), fit)
        self._run("setOverlays", self._overlays[0], fit)

    def set_tile_overlay(self, spec: dict | None) -> None:
        self._tile_overlay = spec
        self._run("setTileOverlay", spec)

    def set_tile_opacity(self, value: float) -> None:
        if self._tile_overlay is not None:
            self._tile_overlay["opacity"] = value
        self._run("setTileOpacity", value)

    def set_picking(self, enabled: bool) -> None:
        self._picking = bool(enabled)
        self._run("setPicking", self._picking)

    def _run(self, function: str, *arguments) -> None:
        if self.view is None or not self._loaded:
            return
        payload = ", ".join(json.dumps(argument, ensure_ascii=False) for argument in arguments)
        self.view.page().runJavaScript(f"if (window.laitoxxReady) {{ {function}({payload}); }}")

    def colors(self) -> dict:
        return {
            "country": self.theme["text_muted_color"],
            "region": self.theme.get("map_region_color", self.theme["accent_color"]),
            "city": self.theme.get("map_city_color", "#efaa53"),
            "leak": self.theme.get("danger_color", "#f48b99"),
            "wifi": "#ff0055",
        }

    def _pins(self) -> list[dict]:
        colors = self.colors()
        pins = []
        for layer in self.layers:
            role = str(layer.get("role", "leak"))
            count = int(layer.get("count", 1) or 1)
            name = _esc(layer.get("name", ""))
            label = name + (f" &times;{count}" if count > 1 else "")
            if role == "leak":
                precision = translator.get("phone_precision_" + str(layer.get("precision", "area")))
                details = _esc(layer.get("resolved", "")) + "<br>" + _esc(precision)
            elif role == "wifi":
                details = "Wi-Fi BSSID"
            else:
                details = _esc(translator.get("phone_" + role)) + "<br>" + _esc(layer.get("source", ""))
            geometry = layer.get("geometry") if role not in {"leak", "wifi"} else None
            pins.append({
                "role": role,
                "lat": float(layer["latitude"]),
                "lon": float(layer["longitude"]),
                "precision": str(layer.get("precision", "exact" if role == "wifi" else "area")),
                "color": icon_color(colors.get(role, self.theme["accent_color"])).name(),
                "geometry": geometry if isinstance(geometry, dict) else None,
                "label": label,
                "popup": f"<b>{label}</b><br><span class='leak-meta'>{details}</span>",
            })
        return pins

    def _push(self, fit: bool) -> None:
        self._run("setPins", self._pins(), fit)

    def set_layers(self, layers, *, fit: bool = True) -> None:
        self.layers = list(layers)
        if self.native is not None:
            self.native.placeholder_key = self.placeholder_key
            self.native.set_layers(self.layers, fit=fit)
            return
        self._push(fit)

    def set_focus(self, latitude: float, longitude: float, label: str = "", *, details: str = "", zoom: int = 17) -> None:
        self._focus = {
            "lat": float(latitude),
            "lon": float(longitude),
            "label": _esc(label),
            "popup": f"<b>{_esc(label)}</b><br><span class='leak-meta'>{_esc(details)}<br>{latitude:.6f}, {longitude:.6f}</span>",
            "zoom": zoom,
        }
        if self.native is not None:
            self.native.set_layers(self.layers + [{
                "role": "leak", "name": label or f"{latitude:.5f}, {longitude:.5f}", "latitude": latitude,
                "longitude": longitude, "precision": "exact", "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
            }])
            return
        self._run("setFocus", self._focus)

    def clear_focus(self) -> None:
        self._focus = None
        self._run("setFocus", None)

    def set_area(self, features: list[dict], *, center: tuple[float, float] | None = None, radius: int = 200) -> None:
        from .web_map_payloads import area_payload

        self._area = area_payload(features, center, radius)
        self._run("setArea", self._area)

    def clear_area(self) -> None:
        self._area = None
        self._run("setArea", None)

    def set_info(self, context: dict | None) -> None:
        if not context:
            self._info = ([], "")
            self._run("setInfo", [], "")
            return
        from .web_map_payloads import info_rows

        self._info = info_rows(context, self.theme["accent_color"])
        self._run("setInfo", *self._info)

    def fit_area(self) -> None:
        if self.native is not None:
            self.native.fit_area()
        else:
            self._run("fitPins")

    def update_theme(self, theme) -> None:
        self.theme = resolved_theme(theme)
        if self.native is not None:
            self.native.placeholder_key = self.placeholder_key
            self.native.update_theme(theme)
            return
        self._load_page()

    def stop(self) -> None:
        if self.view is not None:
            self.view.stop()


AreaMap = LeakWebMap
