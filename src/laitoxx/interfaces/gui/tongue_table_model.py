from __future__ import annotations

import json
from functools import lru_cache

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QTableView

from laitoxx.core.localization.i18n import translator


def entity_values(row):
    details = row.get("details") or {}
    evidence = row.get("evidence") or details.get("evidence") or ""
    if not isinstance(evidence, str):
        evidence = json.dumps(evidence, ensure_ascii=False, default=str)
    return (
        row.get("type", ""), row.get("label") or row.get("id", ""),
        row.get("confidence", details.get("confidence", "-")), evidence,
    )


def timeline_values(row):
    direction = row.get("direction")
    if direction in {"in", "out"}:
        flow = translator.get("tongue_flow_in" if direction == "in" else "tongue_flow_out")
        counterparty = row.get("source" if direction == "in" else "destination") or ""
    else:
        flow = row.get("event_type") or row.get("relation") or ""
        counterparty = f"{row.get('old_owner') or ''} → {row.get('new_owner') or ''}".strip(" →")
    amount = row.get("amount_ton")
    if amount is None:
        amount = row.get("price_ton")
    usd = row.get("amount_usd")
    evidence = row.get("comment") or row.get("classification") or row.get("evidence") or ""
    if not isinstance(evidence, str):
        evidence = " · ".join(map(str, evidence))
    return (
        row.get("transaction_time") or row.get("created_at") or "", flow, counterparty,
        f"{float(amount):,.6f}" if amount is not None else "-",
        f"≈ ${float(usd):,.2f}" if usd is not None else "-",
        row.get("timeline_asset") or row.get("nft_address") or evidence,
    )


class EvidenceTableModel(QAbstractTableModel):
    def __init__(self, headers, values, parent=None):
        super().__init__(parent)
        self.headers = headers
        self.rows = []
        self.values = values
        self._display = lru_cache(maxsize=512)(self._row_values)
        self._tooltip = lru_cache(maxsize=32)(self._row_tooltip)

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self._display.cache_clear()
        self._tooltip.cache_clear()
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def _row_values(self, row):
        return tuple(
            value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
            for value in self.values(self.rows[row])
        )

    def _row_tooltip(self, row):
        return json.dumps(self.rows[row], ensure_ascii=False, indent=2, default=str)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self._display(index.row())[index.column()]
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._tooltip(index.row())
        if role == Qt.ItemDataRole.UserRole:
            return self.rows[index.row()]
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        return self.headers[section] if orientation == Qt.Orientation.Horizontal else str(section + 1)


class EvidenceTable(QTableView):
    def __init__(self, headers, values):
        super().__init__()
        self.evidence = EvidenceTableModel(headers, values, self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.evidence)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setModel(self.proxy)
        self.setSortingEnabled(True)
        self.horizontalHeader().setResizeContentsPrecision(100)

    def set_rows(self, rows):
        self.evidence.set_rows(rows)

    def rowCount(self):
        return len(self.evidence.rows)
