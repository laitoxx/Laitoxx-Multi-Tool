from __future__ import annotations

import os
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QListWidget

from laitoxx.features.osint.username_osint.models import CheckResult
from laitoxx.interfaces.gui.graph_suggestion_dialog import review_suggestions
from laitoxx.interfaces.gui.tongue_window import TongueWindow
from laitoxx.interfaces.gui.username_widget_correlation_worker import _CorrelationWorker
from laitoxx.shared.graph.model import Graph, Node
from laitoxx.shared.graph.relationship_suggestions import suggest_relationships


def ui_checks():
    app = QApplication.instance() or QApplication([])
    window = TongueWindow()
    options = window._make_options() if hasattr(window, "_make_options") else window._options()
    assert options.trace_fund_flows and options.flow_depth == 2 and options.flow_wallet_budget == 8
    a, b = "0:" + "a" * 64, "0:" + "b" * 64
    window.report = {
        "summary": {"seed_raw": a},
        "graph": {"nodes": [], "edges": []},
        "fund_flows": {
            "status": "complete_with_limits",
            "paths": [],
            "direct_counterparties": [
                {
                    "direction": "out",
                    "address": b,
                    "count": 1,
                    "amount_nano": "1000000001",
                    "service": {"label": "Test Exchange", "country": "Test Country", "source": "fixture"},
                }
            ],
        },
    }
    window._populate_report()
    panel = window.flow_panel
    assert panel.table.rowCount() == 1 and panel.table.item(0, 5).text() == "1.000000001"
    panel.search.setText("absent")
    assert panel.table.isRowHidden(0)
    panel.search.setText("Test Country")
    assert not panel.table.isRowHidden(0)
    window.trace_flows.setChecked(False)
    options = window._make_options() if hasattr(window, "_make_options") else window._options()
    assert not options.trace_fund_flows
    graph = Graph()
    graph.nodes = [Node(label="a@example.org", node_type="Email"), Node(label="example.org", node_type="Domain")]
    suggestions = suggest_relationships(graph)

    def choose():
        dialog = app.activeModalWidget()
        assert isinstance(dialog, QDialog)
        listing = dialog.findChild(QListWidget)
        assert listing.count() == 1 and listing.item(0).checkState() == Qt.CheckState.Unchecked
        listing.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.accept()

    QTimer.singleShot(10, choose)
    assert review_suggestions(window, graph, suggestions) == suggestions
    window.close()
    app.processEvents()
    print("PASS flow options, exact display, table filter, full evidence population, selectable graph proposals")


def worker_checks():
    class Downloader:
        def download(self, *_):
            raise ValueError("Broken image")

    results = [
        CheckResult(
            site_name="A",
            url="https://a.example/ann",
            status="confirmed",
            observed_username="ann",
            identity_avatar_url="https://a.example/avatar",
        ),
        CheckResult(
            site_name="B",
            url="https://b.example/ann",
            status="confirmed",
            observed_username="ann",
            profile_links=["https://a.example/ann"],
        ),
    ]
    worker = _CorrelationWorker(results, "ann", Downloader(), {})
    completed, errors = [], []
    worker.completed.connect(lambda rows, _: completed.extend(rows))
    worker.failed.connect(errors.append)
    worker.run()
    assert not errors and len(completed) == 1
    assert completed[0]["verdict"] == "possible_public_association"
    assert "Avatar unavailable" in completed[0]["first"]["provenance"][0]
    with patch.object(worker, "isInterruptionRequested", return_value=True):
        worker.run()
    assert len(completed) == 1
    print("PASS correlation worker corrupt image isolation, attributed links, cancellation")


if __name__ == "__main__":
    ui_checks()
    worker_checks()
