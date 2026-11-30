import math

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsPathItem, QGraphicsScene, QGraphicsView

from laitoxx.core.localization.i18n import translator

from .design_system import resolved_theme
from .vector_icons import icon_color


class PhoneAreaMap(QGraphicsView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate)
        self.layers = []
        self.theme = resolved_theme({})
        self.center_lon = 0
        self._zoom = 0
        self.placeholder_key = "phone_map_waiting"
        self.setMinimumSize(320, 220)

    def colors(self):
        return {"country": self.theme["text_muted_color"],
                "region": self.theme.get("map_region_color", self.theme["accent_color"]),
                "city": self.theme.get("map_city_color", "#efaa53"),
                "leak": self.theme.get("danger_color", "#f48b99")}

    def project(self, coordinates):
        lon, lat = map(float, coordinates[:2])
        if not math.isfinite(lon) or not math.isfinite(lat):
            raise ValueError("Invalid map coordinate")
        lon = self.center_lon + (lon - self.center_lon + 180) % 360 - 180
        lat = max(-85, min(85, lat))
        return QPointF(6378137 * math.radians(lon), -6378137 * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))

    def update_theme(self, theme):
        transform = self.transform()
        center = self.mapToScene(self.viewport().rect().center())
        self.theme = resolved_theme(theme)
        self.setBackgroundBrush(icon_color(self.theme["surface_work_color"]))
        self.set_layers(self.layers, fit=False)
        self.setTransform(transform)
        self.centerOn(center)

    def set_layers(self, layers, *, fit=True):
        self.layers = layers
        self.scene().clear()
        anchor = next((layer for layer in layers if layer.get("role") != "leak"), layers[-1] if layers else None)
        self.center_lon = float(anchor.get("longitude", 0)) if anchor else 0
        if not layers:
            self.scene().addText(translator.get(self.placeholder_key)).setDefaultTextColor(icon_color(self.theme["text_secondary_color"]))
            self.resetTransform()
            self._zoom = 0
            self.setSceneRect(self.scene().itemsBoundingRect())
            return
        for layer in layers:
            self._draw_layer(layer)
        self.setSceneRect(self.scene().itemsBoundingRect())
        if fit:
            self.fit_area()

    def _draw_layer(self, layer):
        geometry = layer.get("geometry", {})
        kind = geometry.get("type")
        coordinates = geometry.get("coordinates", [])
        color = icon_color(self.colors().get(layer["role"], self.theme["accent_color"]))
        polygons = [coordinates] if kind == "Polygon" else coordinates if kind == "MultiPolygon" else []
        path = QPainterPath()
        for polygon in polygons:
            for ring in polygon:
                if len(ring) < 3:
                    continue
                points = [self.project(point) for point in ring]
                path.moveTo(points[0])
                for point in points[1:]:
                    path.lineTo(point)
                path.closeSubpath()
        if not path.isEmpty():
            item = QGraphicsPathItem(path)
            pen = QPen(color, 2)
            pen.setCosmetic(True)
            item.setPen(pen)
            fill = QColor(color)
            fill.setAlpha(58 if layer["role"] == "city" else 32)
            item.setBrush(QBrush(fill))
            item.setToolTip(layer["name"] + "\n" + layer.get("source", ""))
            self.scene().addItem(item)
        point = self.project([layer["longitude"], layer["latitude"]])
        if layer["role"] == "leak":
            self._draw_pin(layer, point, color)
            return
        marker = self.scene().addEllipse(-5, -5, 10, 10, QPen(color), QBrush(color))
        marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        marker.setPos(point)
        label = self.scene().addText(layer["name"])
        label.setDefaultTextColor(icon_color(self.theme["text_primary_color"]))
        label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        label.setPos(point)
        label.setZValue(2)

    def _draw_pin(self, layer, point, color):
        radius = {"exact": 6, "street": 7, "area": 9}.get(layer.get("precision"), 7)
        halo = QColor(color)
        halo.setAlpha(70)
        ring = self.scene().addEllipse(-radius - 5, -radius - 5, (radius + 5) * 2, (radius + 5) * 2, QPen(Qt.PenStyle.NoPen), QBrush(halo))
        ring.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        ring.setPos(point)
        ring.setZValue(3)
        pen = QPen(icon_color(self.theme["surface_base_color"]), 2)
        pen.setCosmetic(True)
        marker = self.scene().addEllipse(-radius, -radius, radius * 2, radius * 2, pen, QBrush(color))
        marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        marker.setPos(point)
        marker.setZValue(4)
        precision = translator.get("phone_precision_" + str(layer.get("precision", "area")))
        tooltip = "\n".join(part for part in (layer["name"], layer.get("resolved", ""), precision) if part)
        ring.setToolTip(tooltip)
        marker.setToolTip(tooltip)
        name = layer["name"] if len(layer["name"]) <= 34 else layer["name"][:32] + "..."
        if layer.get("count", 1) > 1:
            name += f" ×{layer['count']}"
        label = self.scene().addText(name)
        label.setDefaultTextColor(icon_color(self.theme["text_primary_color"]))
        label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        label.setPos(point)
        label.setZValue(5)

    def fit_area(self):
        if not self.layers:
            return
        bounds = self.scene().itemsBoundingRect()
        if bounds.width() < 20000:
            bounds.adjust(-10000, -10000, 10000, 10000)
        if any(layer.get("role") == "leak" for layer in self.layers):
            bounds.adjust(-bounds.width() * .08, -bounds.height() * .1, bounds.width() * .3, bounds.height() * .1)
        self.fitInView(bounds.adjusted(-bounds.width() * .05, -bounds.height() * .05,
                                      bounds.width() * .05, bounds.height() * .05), Qt.AspectRatioMode.KeepAspectRatio)
        self._zoom = 0

    def wheelEvent(self, event):
        step = 1 if event.angleDelta().y() > 0 else -1
        if -5 <= self._zoom + step <= 12:
            self._zoom += step
            self.scale(1.2 ** step, 1.2 ** step)
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._zoom == 0:
            self.fit_area()
