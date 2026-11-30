from __future__ import annotations

import base64

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QHeaderView, QLabel, QTableWidget, QTableWidgetItem

from laitoxx.core.localization.i18n import translator


def _t(key: str, **kwargs) -> str:
    return translator.get(key, **kwargs)


def pixmap_from_uri(uri: str) -> QPixmap:
    pixmap = QPixmap()
    if uri.startswith("data:image/") and "," in uri:
        pixmap.loadFromData(base64.b64decode(uri.split(",", 1)[1]))
    return pixmap


def make_table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().hide()
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setAlternatingRowColors(True)
    table.setSortingEnabled(True)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(True)
    return table


def fill(table: QTableWidget, rows: list[list]) -> None:
    table.setSortingEnabled(False)
    table.setRowCount(len(rows))
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            item = QTableWidgetItem()
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                item.setData(Qt.ItemDataRole.DisplayRole, value)
            else:
                item.setText("" if value is None else str(value))
            item.setToolTip(item.text())
            table.setItem(row, column, item)
    table.resizeColumnsToContents()
    table.setSortingEnabled(True)


def state_text(state: str) -> str:
    key = f"mc_state_{state}"
    text = _t(key)
    return text if text != key else _t("mc_state_error")


def yes_no(value) -> str:
    return _t("mc_yes") if value is True else _t("mc_no") if value is False else "-"


class MinecraftViewsMixin:
    def _populate(self, report) -> None:
        identity = report.identity
        self._render_identity(report)
        fill(self.servers_table, [[s.name, s.address, s.last_seen, s.hours_played, yes_no(s.online),
                                   f"{s.players_online}/{s.players_max}" if s.players_online is not None else "",
                                   s.version, _t("mc_yes") if s.player_present else "", s.alias] for s in report.servers])
        fill(self.profiles_table, [[p.site, p.category, p.url, "; ".join(f"{k}: {v if isinstance(v, str) else len(v)}" for k, v in p.fields.items())]
                                   for p in report.profiles])
        fill(self.sanctions_table, [[s.network, s.kind, s.reason, s.staff, s.date, s.expires, yes_no(s.active)] for s in report.sanctions])
        fill(self.discord_table, [[d.discord_id, d.username, d.global_name, d.created_at, d.source, d.confidence] for d in report.discord])
        fill(self.correlation_table, [[c.subject, c.relation, c.confidence, c.evidence] for c in report.correlations])
        fill(self.sources_table, [[s.source, state_text(s.state)] for s in report.sources])
        fill(self.pivots_table, [[p.kind, p.label, p.url] for p in report.pivots])
        self._render_capes(report)
        servers = report.network.get("servers", [])
        fill(self.network_table, [[n.get("address"), n.get("ip"), n.get("software") or n.get("version"), n.get("favicon_hash", ""),
                                   ", ".join(map(str, (n.get("exposure") or {}).get("ports", []))),
                                   len((n.get("exposure") or {}).get("vulns", []))] for n in servers])
        counts = {"servers": len(report.servers), "profiles": len(report.profiles), "sanctions": len(report.sanctions),
                  "correlations": len(report.correlations)}
        for key, label in self.tab_labels.items():
            self.tabs.setTabText(self.tabs.indexOf(self.tab_pages[key]), f"{label} ({counts[key]})" if counts.get(key) else label)
        if identity is not None:
            self.status.setText(_t("mc_done", servers=len(report.servers), profiles=len(report.profiles)))

    def _render_identity(self, report) -> None:
        identity = report.identity
        body = pixmap_from_uri(report.renders.get("body", ""))
        self.skin_label.setPixmap(body.scaledToHeight(240, Qt.TransformationMode.FastTransformation) if not body.isNull() else QPixmap())
        if identity is None:
            self.identity_label.setText(_t("mc_no_identity"))
            return
        rows = [
            (_t("mc_username"), identity.username),
            (_t("mc_account"), _t("mc_premium") if identity.premium else _t("mc_offline_only")),
            ("UUID", identity.uuid or "-"),
            (_t("mc_offline_uuid"), identity.offline_uuid),
            (_t("mc_aliases"), ", ".join(identity.aliases)),
            (_t("mc_skin_hash"), identity.skin_sha256[:24] + ("..." if identity.skin_sha256 else "")),
            (_t("mc_tracked_since"), identity.created_at or "-"),
        ]
        self.identity_label.setText("<br>".join(f"<b>{key}:</b> {value}" for key, value in rows))

    def _render_capes(self, report) -> None:
        while self.capes_layout.count():
            item = self.capes_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for cape in report.capes:
            label = QLabel()
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pixmap = pixmap_from_uri(cape.image)
            if not pixmap.isNull():
                label.setPixmap(pixmap)
            label.setToolTip(cape.url)
            caption = QLabel(f"{cape.provider}: {_t('mc_cape_active') if cape.active else _t('mc_cape_none')}")
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.capes_layout.addWidget(label)
            self.capes_layout.addWidget(caption)
        self.capes_layout.addStretch()
