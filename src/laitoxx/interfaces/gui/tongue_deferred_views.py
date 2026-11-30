from __future__ import annotations

import json

from PyQt6 import sip
from PyQt6.QtCore import QObject, pyqtSignal

from laitoxx.features.osint.tongue.graph_adapter import report_to_graph

from .graph_native_layout import NativeViewLayoutMixin
from .graph_native_render import NativeViewRenderMixin
from .worker_task import WorkerTask


class GraphPreparation(NativeViewLayoutMixin):
    MAX_RENDER_NODES = 260
    MAX_RENDER_EDGES = 520
    _build_backbone_edge_ids = NativeViewRenderMixin._build_backbone_edge_ids

    def __init__(self):
        self._layout_mode = "network"
        self._root_id = ""
        self._layout_communities = []

    def prepare(self, graph):
        positions = self._layout_positions(graph)
        return dict(
            positions=positions, root=self._root_id, communities=self._layout_communities,
            backbone=self._build_backbone_edge_ids(graph),
        )


class ReportViewWorker(QObject):
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, report, kind):
        super().__init__()
        self.report, self.kind = report, kind

    def run(self):
        try:
            if self.kind == "json":
                result = {"text": json.dumps(self.report, ensure_ascii=False, indent=2, default=str)}
            else:
                preparation = GraphPreparation()
                graph, nodes, edges = report_to_graph(
                    self.report, preparation.MAX_RENDER_NODES, preparation.MAX_RENDER_EDGES,
                )
                result = dict(graph=graph, nodes=nodes, edges=edges, prepared=preparation.prepare(graph))
            self.finished.emit(result)
        except Exception as exc:
            self.error.emit(str(exc))


class DeferredReportViews:
    def _init_deferred_views(self):
        self._view_tasks = {}
        self._view_ready = set()
        self.tabs.currentChanged.connect(self._ensure_report_view)
        self.finished.connect(self._cancel_report_views)

    def _cancel_report_views(self, *_):
        for task in self._view_tasks.values():
            if not sip.isdeleted(task):
                task.cancel()
        self._view_tasks.clear()

    def _invalidate_report_views(self):
        from laitoxx.shared.graph.model import Graph

        self._cancel_report_views()
        self._view_ready.clear()
        self.raw_json.clear()
        self.graph_editor.set_graph(Graph())
        self.graph_notice.clear()
        self._ensure_report_view()

    def _ensure_report_view(self, *_):
        if self.report is None:
            return
        page = self.tabs.currentWidget()
        kind = "graph" if page is self._graph_tab else "json" if page is self._json_tab else ""
        if not kind or kind in self._view_ready or kind in self._view_tasks:
            return
        callback = self._graph_prepared if kind == "graph" else self._json_prepared
        self._view_tasks[kind] = WorkerTask(
            self, ReportViewWorker(self.report, kind), result=callback, error=self._view_failed,
        )

    def _graph_prepared(self, result):
        from .tongue_window_context import _t

        notice = ""
        if result["nodes"] or result["edges"]:
            notice = _t(
                "tongue_graph_limited",
                "Safety projection omitted {nodes} entities and {edges} relations; full data remains in JSON.",
                nodes=result["nodes"], edges=result["edges"],
            )
        self.graph_notice.setText(notice)
        self.graph_editor.set_graph(result["graph"], notice, prepared=result["prepared"])
        self._view_ready.add("graph")
        self._view_tasks.pop("graph", None)

    def _json_prepared(self, result):
        self.raw_json.setPlainText(result["text"])
        self._view_ready.add("json")
        self._view_tasks.pop("json", None)

    def _view_failed(self, message):
        self.graph_notice.setText(message)
        self.status.setText(message)
        self._cancel_report_views()
