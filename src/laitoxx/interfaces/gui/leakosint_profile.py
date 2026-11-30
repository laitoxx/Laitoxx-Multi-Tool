from __future__ import annotations

import json

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from laitoxx.features.osint.leakosint import estimated_price, load_config

from .flow_layout import FlowLayout
from .leakosint_widgets import CATEGORY_TONES, FOLLOW_UP, SUMMARY_SECTIONS, Chip, IconLabel, _t, field_label
from .vector_icons import icon


class LeakProfileMixin:
    def _build_profile(self, report) -> None:
        if report.hidden:
            note = QFrame()
            note.setObjectName("LeakProfileCard")
            row = QHBoxLayout(note)
            row.addWidget(IconLabel("lock", self.theme["warning_color"], 18))
            text = QLabel(_t("lk_hidden_note", count=report.hidden, databases=report.credential_databases))
            text.setWordWrap(True)
            row.addWidget(text, 1)
            self.profile_layout.addWidget(note)
        for key, icon_name, category in SUMMARY_SECTIONS:
            values = report.summary.get(key)
            if not values:
                continue
            self.profile_layout.addWidget(self._summary_card(key, icon_name, category, values))
        if report.addresses:
            values = report.addresses
            self.profile_layout.addWidget(self._summary_card("addresses", "ip-pin", "address", values))
        self.profile_layout.addStretch(1)

    def _summary_card(self, key, icon_name, category, values) -> QFrame:
        tone = self.theme.get(CATEGORY_TONES.get(category, "accent") + "_color", self.theme["accent_color"])
        frame = QFrame()
        frame.setObjectName("LeakProfileCard")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(8)
        header = QHBoxLayout()
        header.addWidget(IconLabel(icon_name, tone, 16))
        title = QLabel(_t("lk_sum_" + key))
        title.setObjectName("LeakSectionTitle")
        header.addWidget(title, 1)
        count = QLabel(str(len(values)))
        count.setObjectName("LeakBadge")
        header.addWidget(count)
        layout.addLayout(header)
        holder = QWidget()
        flow = FlowLayout(holder, 6)
        limit = 14
        for value, hits in values[:limit]:
            chip = Chip(value, hits, icon_name, tone)
            chip.setMenu(self._chip_menu(key, value, chip))
            flow.addWidget(chip)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        holder.setSizePolicy(policy)
        layout.addWidget(holder)
        if len(values) > limit:
            more = QLabel(_t("lk_more", count=len(values) - limit))
            more.setObjectName("Muted")
            layout.addWidget(more)
        return frame

    def _chip_menu(self, key: str, value: str, parent) -> QMenu:
        menu = QMenu(parent)
        copy_action = menu.addAction(icon("copy", self.theme["text_secondary_color"]), _t("lk_copy"))
        copy_action.triggered.connect(lambda: QApplication.clipboard().setText(value))
        menu.addAction(icon("filter", self.theme["text_secondary_color"]), _t("lk_filter_by")).triggered.connect(
            lambda: self.filter_input.setText(value)
        )
        if key == "social" and (value.startswith(("http", "vk.com", "t.me"))):
            url = value if value.startswith("http") else "https://" + value
            menu.addAction(icon("external", self.theme["text_secondary_color"]), _t("lk_open_link")).triggered.connect(
                lambda: QDesktopServices.openUrl(QUrl(url))
            )
        if key in FOLLOW_UP and load_config().configured:
            menu.addSeparator()
            action = menu.addAction(icon("search", self.theme["accent_color"]), _t("lk_search_this"))
            action.triggered.connect(lambda: self.confirm_follow_up(value))
        return menu

    def confirm_follow_up(self, value: str) -> None:
        config = load_config()
        query = value
        price = estimated_price(query, config.limit)
        left = config.requests_left
        text = _t("lk_confirm_text", query=query, price=f"{price:.4f}", left="?" if left is None else left)
        answer = QMessageBox.question(self, _t("lk_confirm_title"), text)
        if answer == QMessageBox.StandardButton.Yes:
            self.run(query, push=True)

    def go_back(self) -> None:
        if not self.history:
            return
        self.cancel()
        report = self.history.pop()
        self.show_report(report, push=False)
        self.report_changed.emit(report)

    def record_widget(self, record, index: int) -> QFrame:
        frame = QFrame()
        frame.setObjectName("LeakRecord")
        grid = QGridLayout(frame)
        grid.setContentsMargins(10, 8, 10, 8)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(3)
        number = QLabel(f"#{index}")
        number.setObjectName("LeakRecordIndex")
        grid.addWidget(number, 0, 0, 1, 3)
        row = 1
        for item in record.fields:
            tone = self.theme.get(CATEGORY_TONES.get(item.category, "text_secondary") + "_color", self.theme["accent_color"])
            grid.addWidget(IconLabel("lock" if item.masked else item.icon, tone, 14), row, 0, Qt.AlignmentFlag.AlignTop)
            label = QLabel(field_label(item.key, item.label))
            label.setObjectName("LeakFieldLabel")
            label.setToolTip(item.key)
            grid.addWidget(label, row, 1, Qt.AlignmentFlag.AlignTop)
            value = QLabel(item.value)
            value.setObjectName("LeakMasked" if item.masked else "LeakFieldValue")
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            if item.masked:
                value.setToolTip(_t("lk_masked_tip"))
            grid.addWidget(value, row, 2)
            row += 1
        if record.hidden:
            grid.addWidget(IconLabel("lock", self.theme["warning_color"], 14), row, 0)
            hidden = QLabel(_t("lk_record_hidden", count=record.hidden))
            hidden.setObjectName("Muted")
            grid.addWidget(hidden, row, 1, 1, 2)
        grid.setColumnStretch(2, 1)
        grid.setColumnMinimumWidth(1, 120)
        return frame

    def apply_filter(self) -> None:
        needle = self.filter_input.text().strip().casefold()
        category = self.category_filter.currentData() or ""
        visible = 0
        for card in self.cards:
            shown = card.matches(needle, category)
            card.setVisible(shown)
            visible += shown
        if self.report is not None and self.report.found:
            self.expand_button.setEnabled(visible > 0)

    def toggle_all(self) -> None:
        expand = not all(card.toggle.isChecked() for card in self.cards if card.isVisible())
        for card in self.cards:
            if card.isVisible():
                card.toggle.setChecked(expand)
        self.expand_button.setText(_t("lk_collapse_all" if expand else "lk_expand_all"))

    def build_report(self):
        from laitoxx.app.reporting import data_report

        return data_report("person_search", self.report.to_dict()) if self.report is not None else None

    def export_report(self) -> None:
        if self.report is None:
            return
        name = "".join(char if char.isalnum() else "_" for char in self.report.query)[:40] or "report"
        path, _ = QFileDialog.getSaveFileName(self, _t("lk_export"), f"leakosint_{name}.json", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.report.to_dict(), handle, ensure_ascii=False, indent=2)
        except OSError as error:
            QMessageBox.warning(self, _t("lk_export"), str(error))
