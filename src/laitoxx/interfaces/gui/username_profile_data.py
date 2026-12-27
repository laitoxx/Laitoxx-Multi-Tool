from __future__ import annotations

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QAbstractItemView, QDialog, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.username_osint.models import CheckResult
from laitoxx.interfaces.gui.design_system import build_workspace_qss


def _t(key: str) -> str:
    return translator.get(key)


def profile_rows(results: list[CheckResult]) -> list[tuple[str, str, str]]:
    rows = []
    for result in sorted(results, key=lambda item: item.site_name.casefold()):
        values = [("name", result.display_name), ("account_id", result.account_id), *result.profile_facts.items(), ("bio", result.bio)]
        rows += [(result.site_name, _t(f"uo_fact_{name}"), value) for name, value in values if value]
        rows += [(result.site_name, _t("uo_fact_link"), link) for link in result.profile_links]
    return rows


class ProfileDataDialog(QDialog):
    def __init__(self, results: list[CheckResult], theme_data: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_t("uo_profile_data"))
        self.resize(900, 560)
        self.setStyleSheet(build_workspace_qss(theme_data or {}))
        layout = QVBoxLayout(self)
        rows = profile_rows(results)
        note = QLabel(_t("uo_profile_data_note") if rows else _t("uo_profile_data_empty"))
        note.setWordWrap(True)
        note.setObjectName("Muted")
        layout.addWidget(note)
        self.table = QTableWidget(len(rows), 3)
        self.table.setHorizontalHeaderLabels([_t("uo_column_site"), _t("uo_column_field"), _t("uo_column_value")])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(row, column, item)
        self.table.setColumnWidth(0, 170)
        self.table.setColumnWidth(1, 200)
        self.table.cellDoubleClicked.connect(self._open)
        layout.addWidget(self.table, 1)

    def _open(self, row: int, _column: int) -> None:
        # I open only addresses of the link rows, so an address inside a biography is never followed by accident.
        if self.table.item(row, 1).text() == _t("uo_fact_link"):
            QDesktopServices.openUrl(QUrl(self.table.item(row, 2).data(Qt.ItemDataRole.DisplayRole)))
