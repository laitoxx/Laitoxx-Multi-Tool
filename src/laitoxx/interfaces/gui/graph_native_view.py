# ruff: noqa: E701, E702

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import (
    QGraphicsScene,
    QGraphicsView,
    QLabel,
)

from laitoxx.core.settings.app_settings import settings
from laitoxx.interfaces.gui.design_system import resolved_theme
from laitoxx.shared.graph.model import Graph

from .graph_native_edge import _NativeEdgeItem
from .graph_native_interaction import NativeViewInteractionMixin
from .graph_native_layout import NativeViewLayoutMixin
from .graph_native_node import _NativeNodeItem
from .graph_native_render import NativeViewRenderMixin
from .graph_navigation import GraphNavigation


class NativeGraphView(
    NativeViewRenderMixin,
    NativeViewLayoutMixin,
    NativeViewInteractionMixin,
    QGraphicsView,
):


    node_context_requested = pyqtSignal(str, int, int)
    background_context_requested = pyqtSignal(int, int)
    node_selected = pyqtSignal(str)
    edge_selected = pyqtSignal(str)
    context_menu_requested = pyqtSignal(str, str, int, int)
    MAX_RENDER_NODES = 260
    MAX_RENDER_EDGES = 520

    def __init__(self, parent=None):
        super().__init__(parent)
        self._power_saving = False
        self._surface_gradients = True
        self._graph_glow = True
        self._scene = QGraphicsScene(self)
        self._scene.setItemIndexMethod(QGraphicsScene.ItemIndexMethod.BspTreeIndex)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self._theme = resolved_theme({})
        self._theme_colors = {}
        self._fonts = {}
        self._graph = Graph()
        self._navigation = GraphNavigation(self)
        self._node_items: dict[str, _NativeNodeItem] = {}
        self._edge_items: dict[str, _NativeEdgeItem] = {}
        self._layout_mode = "hierarchy"
        self._query = ""
        self._type = ""
        self._type_filter_mode = "include"
        self.show_labels = True
        self._focus_pending = False
        self._root_id = ""
        self._emphasized_node = ""
        self._backbone_edge_ids: set[str] = set()
        self._layout_communities: list[set[str]] = []
        self._secondary_edges_requested = False
        self._show_secondary_edges = True
        self._hover_text = ""
        self._hover_card = QLabel(self.viewport())
        self._hover_card.setObjectName("GraphHoverCard")
        self._hover_card.setTextFormat(Qt.TextFormat.PlainText)
        self._hover_card.setWordWrap(True)
        self._hover_card.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._hover_card.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._hover_card.hide()
        self._hover_show_timer = QTimer(self)
        self._hover_show_timer.setSingleShot(True)
        self._hover_show_timer.timeout.connect(self._display_hover_card)
        self._hover_hide_timer = QTimer(self)
        self._hover_hide_timer.setSingleShot(True)
        self._hover_hide_timer.timeout.connect(self._hover_card.hide)
        self.apply_theme(self._theme)
        self.set_power_saving(settings.performance_mode)
        self.refresh_effects()

    def refresh_effects(self):
        from laitoxx.core.settings.visual_effects import effect_enabled

        if not effect_enabled("graph_motion"):
            self._navigation.finish()
        gradients, glow = effect_enabled("surface_gradients"), effect_enabled("graph_glow")
        if (gradients, glow) != (self._surface_gradients, self._graph_glow):
            self._surface_gradients, self._graph_glow = gradients, glow
            for node in self._node_items.values():
                node.update()
            for edge in self._edge_items.values():
                edge.update_style()

    def set_power_saving(self, enabled):
        if enabled == self._power_saving:
            return
        self._power_saving = enabled
        self._navigation.finish()
        self.setRenderHint(QPainter.RenderHint.Antialiasing, not enabled)
        mode = QGraphicsView.ViewportUpdateMode
        self.setViewportUpdateMode(mode.MinimalViewportUpdate if enabled else mode.SmartViewportUpdate)
        for node in self._node_items.values():
            node.update()
        for edge in self._edge_items.values():
            edge.update_path()
        self.viewport().update()

    def invalidate_scene_rect(self, rect) -> None:
        dirty = self.mapFromScene(rect).boundingRect().adjusted(-3, -3, 3, 3)
        self.viewport().update(dirty)

    def hideEvent(self, event) -> None:
        self._navigation.stop()
        super().hideEvent(event)
