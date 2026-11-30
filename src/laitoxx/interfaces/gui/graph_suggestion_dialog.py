from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QVBoxLayout

from laitoxx.core.localization.i18n import translator


def review_suggestions(parent, graph, suggestions):
    dialog = QDialog(parent)
    dialog.setWindowTitle(translator.get("ge_relationships"))
    dialog.resize(880, 580)
    layout = QVBoxLayout(dialog)
    note = QLabel(translator.get("ge_suggestion_evidence_note"))
    note.setWordWrap(True)
    layout.addWidget(note)
    listing = QListWidget()
    labels = {node.id: node.label for node in graph.nodes}
    for suggestion in suggestions:
        text = (
            f"{labels[suggestion.source_id]} -> {labels[suggestion.target_id]}\n"
            f"{suggestion.label} ({suggestion.confidence:.0%})\n{suggestion.reason}"
        )
        item = QListWidgetItem(text, listing)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Unchecked)
        item.setToolTip(suggestion.reason)
    layout.addWidget(listing)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return []
    return [
        suggestion
        for index, suggestion in enumerate(suggestions)
        if listing.item(index).checkState() == Qt.CheckState.Checked
    ]
