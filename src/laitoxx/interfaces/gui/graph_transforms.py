from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QMenu, QVBoxLayout

from laitoxx.app.transforms import Found, Transform, TransformError, TransformResult, apply_result, transforms_for
from laitoxx.interfaces.gui.graph_ui_style import _t
from laitoxx.interfaces.gui.photo_geo_case import FunctionWorker
from laitoxx.interfaces.gui.vector_icons import icon
from laitoxx.shared.graph.model import Graph, Node

REVIEW_LIMIT = 12


def choose_items(parent, title: str, items: list[Found]) -> list[Found]:
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.resize(720, 520)
    layout = QVBoxLayout(dialog)
    note = QLabel(_t("gt_choose", count=len(items)))
    note.setWordWrap(True)
    layout.addWidget(note)
    listing = QListWidget()
    for found in items:
        item = QListWidgetItem(f"{found.label}  ({found.node_type}, {found.relation})", listing)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked)
        item.setToolTip(found.description)
    layout.addWidget(listing)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    toggle = buttons.addButton(_t("gt_clear"), QDialogButtonBox.ButtonRole.ActionRole)

    def switch() -> None:
        marked = any(listing.item(row).checkState() == Qt.CheckState.Checked for row in range(listing.count()))
        for row in range(listing.count()):
            listing.item(row).setCheckState(Qt.CheckState.Unchecked if marked else Qt.CheckState.Checked)
        toggle.setText(_t("gt_select_all") if marked else _t("gt_clear"))

    toggle.clicked.connect(switch)
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText(_t("gt_add"))
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return []
    return [found for row, found in enumerate(items) if listing.item(row).checkState() == Qt.CheckState.Checked]


class GraphTransformsMixin:
    # I run one step for one node at a time and never start the next step myself.
    _transform_worker: FunctionWorker | None = None

    def _add_transform_menu(self, menu: QMenu, node: Node) -> None:
        available = transforms_for(node)
        if self._transform_worker is not None:
            menu.addAction(icon("stop"), _t("gt_stop"), self._stop_transform)
            menu.addSeparator()
            return
        if not available:
            return
        submenu = menu.addMenu(icon("search"), _t("gt_menu"))
        previous = None
        for transform, value in sorted(available, key=lambda pair: pair[0].offline):
            if previous is not None and previous != transform.offline:
                submenu.addSeparator()
            previous = transform.offline
            text = _t(f"gt_{transform.identifier}")
            action = submenu.addAction(f"{text} ({_t('gt_offline')})" if transform.offline else text)
            action.triggered.connect(lambda _checked=False, t=transform, v=value: self._start_transform(node, t, v))
        menu.addSeparator()

    def _start_transform(self, node: Node, transform: Transform, value: str) -> None:
        if self._transform_worker is not None:
            return
        graph = self._graph

        def job(cancelled):
            try:
                return transform.run(value, cancelled)
            except TransformError as error:
                return error

        worker = FunctionWorker(job)
        self._transform_worker = worker
        worker.done.connect(lambda result: self._transform_done(worker, graph, node, transform, result))
        worker.failed.connect(lambda message: self._transform_failed(worker, message))
        self.finished.connect(worker.cancel)
        self._set_status(_t("gt_running", name=_t(f"gt_{transform.identifier}"), label=node.label))
        worker.launch()

    def _stop_transform(self) -> None:
        if self._transform_worker is not None:
            self._transform_worker.cancel()
            self._transform_worker = None
            self._set_status(_t("gt_stopped"))

    def _transform_failed(self, worker: FunctionWorker, message: str) -> None:
        if worker is self._transform_worker:
            self._transform_worker = None
            self._set_status(_t("gt_failed", error=message[:200]))

    def _transform_done(self, worker, graph: Graph, node: Node, transform: Transform, result: TransformResult | TransformError) -> None:
        if worker is not self._transform_worker:
            return
        self._transform_worker = None
        if isinstance(result, TransformError):
            self._set_status(_t(str(result)))
            return
        # I drop the answer when another graph was opened or the node was deleted during the request.
        if graph is not self._graph or graph.get_node(node.id) is None:
            return
        items = result.items
        if len(items) > REVIEW_LIMIT:
            items = choose_items(self, _t(f"gt_{transform.identifier}"), items)
        nodes, edges = apply_result(graph, node, items, result.facts, transform.identifier)
        if nodes or edges or result.facts:
            self._refresh_all()
        empty = not result.items and not result.facts
        self._set_status(_t("gt_empty") if empty else _t("gt_added", nodes=nodes, edges=edges))
