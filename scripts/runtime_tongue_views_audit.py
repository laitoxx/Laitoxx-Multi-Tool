from __future__ import annotations

import json
import threading
import time
from unittest.mock import patch

from PyQt6 import sip
from PyQt6.QtCore import QThread
from PyQt6.QtWidgets import QApplication
from runtime_window_lifecycle_audit import events, until

from laitoxx.interfaces.gui.tongue_deferred_views import GraphPreparation
from laitoxx.interfaces.gui.tongue_window import TongueWindow
from laitoxx.interfaces.gui.worker_task import _live_tasks


def fixture(count=600):
    return {
        "summary": {"seed_raw": "wallet:0"},
        "graph": {
            "nodes": [{"id": f"wallet:{i}", "type": "wallet", "label": f"Wallet {i}"} for i in range(count)],
            "edges": [
                {"source": f"wallet:{i}", "target": f"wallet:{(i + offset) % count}", "confidence": 0.8}
                for i in range(count) for offset in (1, 13)
            ],
        },
        "movements": [
            {"movement_id": str(i), "direction": "in", "amount_ton": i / 1000, "source": f"wallet:{i}"}
            for i in range(3000)
        ],
    }


def deferred_views():
    window = TongueWindow()
    window.show()
    window.report = fixture()
    started = time.perf_counter()
    window._populate_report()
    print(f"BENCH report population: {(time.perf_counter() - started) * 1000:.1f} ms")
    assert not window._view_tasks and not window._view_ready
    assert not window.graph_editor._graph.nodes and not window.raw_json.toPlainText()
    assert window.entities.rowCount() == 600 and window.timeline.rowCount() == 3000
    entered, release = threading.Event(), threading.Event()
    original = GraphPreparation.prepare

    def prepare(worker, graph):
        assert QThread.currentThread() != QApplication.instance().thread()
        entered.set()
        assert release.wait(10)
        return original(worker, graph)

    with patch.object(GraphPreparation, "prepare", prepare):
        window.tabs.setCurrentWidget(window._graph_tab)
        until(entered.is_set)
        assert not window._view_ready
        window.target_input.setText("GUI remains responsive")
        assert window.target_input.text() == "GUI remains responsive"
        release.set()
        until(lambda: "graph" in window._view_ready, timeout=45)
    assert len(window.graph_editor._graph.nodes) == 260
    assert window.graph_notice.text()
    positions = {key: item.pos() for key, item in window.graph_editor._mermaid_view._node_items.items()}
    window.tabs.setCurrentIndex(0)
    window.tabs.setCurrentWidget(window._graph_tab)
    events()
    assert positions == {key: item.pos() for key, item in window.graph_editor._mermaid_view._node_items.items()}
    window.tabs.setCurrentWidget(window._json_tab)
    until(lambda: "json" in window._view_ready)
    assert json.loads(window.raw_json.toPlainText()) == window.report
    window.close()
    window.deleteLater()
    events()


def stale_results_and_close():
    window = TongueWindow()
    window.show()
    window.report = fixture(20)
    window._populate_report()
    entered, release = threading.Event(), threading.Event()
    original = GraphPreparation.prepare

    def prepare(worker, graph):
        entered.set()
        assert release.wait(10)
        return original(worker, graph)

    with patch.object(GraphPreparation, "prepare", prepare):
        window.tabs.setCurrentWidget(window._graph_tab)
        until(entered.is_set)
        window.tabs.setCurrentIndex(0)
        window.report = fixture(5)
        window._populate_report()
        release.set()
        until(lambda: not _live_tasks)
        assert not window.graph_editor._graph.nodes and not window._view_ready
        window.tabs.setCurrentWidget(window._graph_tab)
        window.close()
        window.deleteLater()
        events()
        assert sip.isdeleted(window)
        until(lambda: not _live_tasks)


def main():
    app = QApplication(["tongue-views-audit"])
    app.setQuitOnLastWindowClosed(False)
    for case in (deferred_views, stale_results_and_close):
        case()
        print(f"PASS {case.__name__}")
    print("cases=2 failed=0")


if __name__ == "__main__":
    main()
