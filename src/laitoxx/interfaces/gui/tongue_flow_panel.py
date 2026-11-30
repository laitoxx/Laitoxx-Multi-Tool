import json
from decimal import Decimal

from PyQt6.QtWidgets import QAbstractItemView, QLabel, QLineEdit, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from laitoxx.core.localization.i18n import translator


def _t(key):
    return translator.get(key)


class TongueFlowPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        note = QLabel(_t("tongue_flow_note"))
        note.setWordWrap(True)
        layout.addWidget(note)
        self.search = QLineEdit()
        self.search.setPlaceholderText(_t("tongue_flow_search"))
        layout.addWidget(self.search)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                _t(key)
                for key in (
                    "tongue_flow_direction",
                    "tongue_flow_address",
                    "tongue_flow_service",
                    "tongue_flow_country",
                    "tongue_flow_hops",
                    "tongue_flow_amount",
                    "tongue_flow_score",
                    "tongue_flow_source",
                )
            ]
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        self.coverage = QLabel()
        self.coverage.setWordWrap(True)
        layout.addWidget(self.coverage)
        self.search.textChanged.connect(self._filter)

    def populate(self, report):
        flow = report.get("fund_flows") or {}
        rows = []
        for path in flow.get("paths", []):
            service = path.get("service") or {}
            values = (
                _t("tongue_flow_exit" if path["direction"] == "out" else "tongue_flow_entry"),
                path["endpoint"],
                service.get("label"),
                service.get("country") or _t("tongue_flow_unknown"),
                path["hops"],
                " / ".join(str(Decimal(t["amount_nano"]) / 10**9) for t in path["transfers"]),
                path["confidence"],
                service.get("source"),
            )
            rows.append((values, path))
        for counterparty in flow.get("direct_counterparties", []):
            service = counterparty.get("service") or {}
            values = (
                _t("tongue_flow_out" if counterparty["direction"] == "out" else "tongue_flow_in"),
                counterparty["address"],
                service.get("label"),
                service.get("country") or _t("tongue_flow_unknown"),
                1,
                str(Decimal(counterparty["amount_nano"]) / 10**9),
                "",
                service.get("source"),
            )
            rows.append((values, counterparty))
        for counterparty in flow.get("token_counterparties", []):
            service = counterparty.get("service") or {}
            values = (
                _t("tongue_flow_out" if counterparty["direction"] == "out" else "tongue_flow_in"),
                counterparty["address"],
                service.get("label"),
                service.get("country") or _t("tongue_flow_unknown"),
                1,
                counterparty["amount_raw"] + " raw / " + counterparty["asset"],
                "",
                service.get("source"),
            )
            rows.append((values, counterparty))
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for index, (values, detail) in enumerate(rows):
            tooltip = json.dumps(detail, ensure_ascii=False, indent=2)
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value or ""))
                item.setToolTip(tooltip)
                self.table.setItem(index, column, item)
        self.table.setSortingEnabled(True)
        coverage = {
            "status": flow.get("status", "disabled"),
            **(flow.get("coverage") or {}),
            "source_status": [{"url": s.get("url"), "status": s.get("status")} for s in flow.get("sources", [])],
        }
        self.coverage.setText(_t("tongue_flow_coverage") + f": {len(rows)}; " + str(coverage.get("status")))
        self.coverage.setToolTip(json.dumps(coverage, ensure_ascii=False, indent=2))
        self._filter()

    def _filter(self):
        query = self.search.text().strip().casefold()
        for row in range(self.table.rowCount()):
            text = " ".join(self.table.item(row, col).text() for col in range(self.table.columnCount()))
            self.table.setRowHidden(row, query not in text.casefold())
