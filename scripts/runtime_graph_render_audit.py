from __future__ import annotations

import argparse
import math
import statistics
import time
from unittest.mock import patch

from PyQt6.QtCore import QAbstractAnimation, QPoint, QPointF, Qt
from PyQt6.QtGui import QColor, QPixmap, QWheelEvent
from PyQt6.QtWidgets import QApplication

from laitoxx.interfaces.gui.graph_native_edge import _NativeEdgeItem
from laitoxx.interfaces.gui.graph_native_node import _NativeNodeItem
from laitoxx.interfaces.gui.graph_native_view import NativeGraphView
from laitoxx.shared.graph.model import Edge, Graph, Node


class MeasuredView(NativeGraphView):
    def __init__(self):
        self.paint_times = []
        super().__init__()

    def paintEvent(self, event):
        started = time.perf_counter()
        super().paintEvent(event)
        self.paint_times.append((time.perf_counter() - started) * 1000)


def fixture(count: int = 40) -> MeasuredView:
    view = MeasuredView()
    view.resize(1280, 800)
    view.show()
    graph = Graph()
    for index in range(count):
        graph.add_node(Node(f"Node {index}", id=f"n{index}", node_type="Domain"))
    for index in range(count):
        for offset in (1, 13):
            graph.add_edge(Edge(f"n{index}", f"n{(index + offset) % count}", id=f"e{index}-{offset}"))
    view.render_graph(graph)
    QApplication.processEvents()
    for index, item in enumerate(view._node_items.values()):
        item.setPos((index % 15) * 220, (index // 15) * 90)
    view._scene.setSceneRect(view._scene.itemsBoundingRect().adjusted(-80, -80, 80, 80))
    view.fit_graph()
    QApplication.processEvents()
    view._show_secondary_edges = True
    view._apply_filter(fit=False)
    QApplication.processEvents()
    return view


def adjacent_edges_and_styles() -> None:
    view = fixture()
    item = view._node_items["n18"]
    expected = {edge.edge.id for edge in view._edge_items.values() if edge.source is item or edge.target is item}
    assert {edge.edge.id for edge in item._edges} == expected
    updates = []
    original = _NativeEdgeItem._update_geometry

    def record(edge, *args):
        updates.append(edge.edge.id)
        return original(edge, *args)

    with patch.object(_NativeEdgeItem, "_update_geometry", record):
        item.setPos(item.pos() + QPointF(25, 15))
        assert set(updates) == expected and len(updates) == len(expected)
        updates.clear()
        view.emphasize_neighborhood(item.node.id)
        view.clear_emphasis()
        view.apply_theme({"accent_color": "#ff0000"})
        assert not updates, "Changing emphasis or colors must not rebuild edge geometry"

    color = view.theme_color("accent_color", "#ffffff")
    color.setAlpha(0)
    assert view.theme_color("accent_color", "#ffffff") == QColor("#ff0000")
    view.apply_theme({"accent_color": "#00ff00", "font_family": "Monospace"})
    assert view.theme_color("accent_color", "#ffffff") == QColor("#00ff00")
    assert view.graph_font(9).family() == "Monospace"
    previous = item
    view.render_graph(Graph())
    assert not previous._edges and not view._edge_items and not view._node_items
    view.close()
    view.deleteLater()


def cached_paint_and_radius() -> None:
    view = fixture()
    pixmap = QPixmap(view.viewport().size())
    view.viewport().render(pixmap)
    calls = []
    original = _NativeNodeItem.paint

    def paint(item, *args):
        calls.append(item.node.id)
        return original(item, *args)

    with patch.object(_NativeNodeItem, "paint", paint):
        view.viewport().render(pixmap)
        assert len(calls) < len(view._node_items) // 4, "Unchanged nodes should reuse their raster cache"
        calls.clear()
        item = view._node_items["n18"]
        item.setSelected(True)
        item.update()
        view.viewport().render(pixmap)
        assert item.node.id in calls, "Selection must invalidate cached node appearance"

    view.set_layout_mode("network")
    item = view._node_items["n18"]
    edge = item._edges[0]
    previous_path = edge.path()
    item.set_radius(43)
    assert item.boundingRect().bottom() >= item.radius + 31
    assert edge.path() != previous_path
    view.close()
    view.deleteLater()


def smooth_navigation() -> None:
    view = fixture()
    view.resetTransform()
    view.centerOn(QPointF(1500, 120))
    navigation = view._navigation
    animation = navigation.animation
    anchor = QPoint(500, 330)
    before = view.mapToScene(anchor)
    navigation.zoom(1.2, anchor)
    assert math.isclose(view.transform().m11(), 1.0), "Zoom must start without a jump"
    animation.setCurrentTime(60)
    assert 1.0 < view.transform().m11() < 1.2
    navigation.zoom(1.2, anchor)
    animation.setCurrentTime(animation.duration())
    assert math.isclose(view.transform().m11(), 1.44)
    drift = view.mapToScene(anchor) - before
    assert math.hypot(drift.x(), drift.y()) * view.transform().m11() < 4
    navigation.zoom(1.2)
    view.fit_graph()
    assert animation.state() == QAbstractAnimation.State.Stopped

    initial = view.transform().m11()
    event = QWheelEvent(
        QPointF(anchor),
        QPointF(anchor),
        QPoint(),
        QPoint(0, 15),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.ScrollUpdate,
        False,
    )
    view.wheelEvent(event)
    animation.setCurrentTime(animation.duration())
    assert math.isclose(view.transform().m11(), initial * 1.18 ** (15 / 120))
    navigation.zoom(1.2)
    view.hide()
    assert animation.state() == QAbstractAnimation.State.Stopped
    navigation.zoom(1e9)
    assert math.isclose(view.transform().m11(), navigation.MAX_SCALE)
    navigation.zoom(1e-100)
    assert math.isclose(view.transform().m11(), navigation.MIN_SCALE)
    navigation.zoom(float("nan"))
    assert math.isclose(view.transform().m11(), navigation.MIN_SCALE)
    view.close()
    view.deleteLater()


def benchmark() -> None:
    view = fixture(180)
    image = QPixmap(view.viewport().size())
    for scenario in ("drag", "pan", "zoom"):
        view.fit_graph()
        QApplication.processEvents()
        view.paint_times.clear()
        for index in range(120):
            if scenario == "drag":
                view._node_items["n88"].setPos(880 + math.sin(index * 0.1) * 60, 450 + math.cos(index * 0.1) * 60)
            elif scenario == "pan":
                view.centerOn(QPointF(1500 + index * 0.8, 500))
            else:
                factor = 1.002 if index < 60 else 1 / 1.002
                view.scale(factor, factor)
            QApplication.processEvents()

            view.viewport().render(image)
        values = sorted(view.paint_times)
        p95 = values[int(len(values) * 0.95) - 1]
        print(f"BENCH {scenario}: paint median={statistics.median(values):.2f} ms, p95={p95:.2f} ms")
    view.close()
    view.deleteLater()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    for case in (adjacent_edges_and_styles, cached_paint_and_radius, smooth_navigation):
        case()
        print(f"PASS {case.__name__}")
    if args.benchmark:
        benchmark()
    app.processEvents()
    print("cases=3 failed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
