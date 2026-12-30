from __future__ import annotations

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QVBoxLayout

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.paths import BUNDLED_GRAPH_RULES_FILE, GRAPH_RULES_DIR
from laitoxx.shared.graph.model import Graph
from laitoxx.shared.graph.rules import Insight, check_graph, load_rules

from .graph_dialog_theme import owner_theme
from .theme_resolution import resolved_theme

MAX_LABELS = 8
_t = translator.get


def insight_text(insight: Insight) -> tuple[str, str]:
    rule = insight.rule
    if rule.builtin:
        return _t(f"gr_title_{rule.identifier}"), _t(f"gr_advice_{rule.identifier}")
    return rule.title, rule.advice


class GraphInsightsDialog(QDialog):
    def __init__(self, parent, graph: Graph):
        super().__init__(parent)
        self.setWindowTitle(_t("gr_window"))
        self.resize(860, 600)
        self.setObjectName("GraphInsightsDialog")
        base = resolved_theme(owner_theme(parent))["surface_base_color"]
        self.setStyleSheet(f"QDialog#GraphInsightsDialog {{ background: {base}; }}")
        layout = QVBoxLayout(self)
        rules, problems = load_rules(BUNDLED_GRAPH_RULES_FILE, GRAPH_RULES_DIR)
        self.insights = check_graph(graph, rules)
        layout.addWidget(self._label(_t("gr_note", rules=len(rules)) if self.insights else _t("gr_empty", rules=len(rules))))
        if problems:
            layout.addWidget(self._label(_t("gr_problems", problems="\n".join(problems[:5]))))
        self.listing = QListWidget()
        self.listing.setWordWrap(True)
        self.listing.setSpacing(3)
        for insight in self.insights:
            self._add(insight)
        layout.addWidget(self.listing, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(_t("gr_close"))
        self.show_button = buttons.addButton(_t("gr_show"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(_t("gr_folder"), QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(self._open_folder)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.listing.itemDoubleClicked.connect(lambda _item: self.accept())
        self.listing.setCurrentRow(0)
        self.show_button.setEnabled(bool(self.insights))

    @staticmethod
    def _label(text: str) -> QLabel:
        label = QLabel(text)
        # I show plain text, because names of files and rules may contain markup.
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        return label

    def _add(self, insight: Insight) -> None:
        title, advice = insight_text(insight)
        labels = ", ".join(label[:80] for label in insight.labels[:MAX_LABELS])
        if len(insight.labels) > MAX_LABELS:
            labels += " " + _t("gr_more", count=len(insight.labels) - MAX_LABELS)
        heading = f"[{_t(f'gr_severity_{insight.rule.severity}')}] {title}" + (f": {insight.value}" if insight.value else "")
        QListWidgetItem("\n".join(part for part in (heading, labels, advice) if part), self.listing)

    def selected_nodes(self) -> list[str]:
        row = self.listing.currentRow()
        return list(self.insights[row].node_ids) if 0 <= row < len(self.insights) else []

    @staticmethod
    def _open_folder() -> None:
        GRAPH_RULES_DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(GRAPH_RULES_DIR)))
