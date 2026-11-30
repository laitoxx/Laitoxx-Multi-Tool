from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from laitoxx.core.localization.i18n import translator

from .motion_mark import MotionMark
from .vector_icons import icon

SUMMARY_SECTIONS = (
    ("names", "user", "person"),
    ("phones", "phone", "phone"),
    ("emails", "mail", "email"),
    ("birthdays", "calendar", "date"),
    ("usernames", "user-scan", "social"),
    ("social", "link", "social"),
    ("cities", "ip-pin", "address"),
    ("companies", "briefcase", "work"),
    ("vehicles", "car", "vehicle"),
    ("ips", "globe", "network"),
)
FOLLOW_UP = {"names", "phones", "emails", "usernames", "vehicles"}
CATEGORY_TONES = {
    "person": "accent",
    "phone": "success",
    "email": "accent",
    "address": "warning",
    "date": "text_secondary",
    "social": "accent",
    "work": "text_secondary",
    "vehicle": "warning",
    "finance": "warning",
    "document": "danger",
    "network": "text_secondary",
    "other": "text_muted",
}


def _t(key: str, **kwargs) -> str:
    return translator.get(key, **kwargs)


def field_label(key: str, fallback: str) -> str:
    lookup = "lk_f_" + "".join(char for char in key.casefold() if char.isalnum())
    value = translator.get(lookup)
    return fallback if value == lookup else value


class IconLabel(MotionMark):
    def __init__(self, name: str, color: str, size: int = 16, parent=None):
        super().__init__(name, color, size, parent)


class FitHeightWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.sync_height()

    def sync_height(self):
        layout = self.layout()
        if layout is None or self.width() <= 0:
            return
        needed = layout.heightForWidth(self.width()) if layout.hasHeightForWidth() else layout.minimumSize().height()
        if needed > 0 and needed != self.minimumHeight():
            self.setMinimumHeight(needed)

    def event(self, event):
        result = super().event(event)
        if event.type() == event.Type.LayoutRequest:
            self.sync_height()
        return result


class StatTile(QFrame):
    def __init__(self, title: str, icon: str, parent=None):
        super().__init__(parent)
        self.setObjectName("LeakStat")
        self.icon_name = icon
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)
        self.mark = QLabel()
        self.mark.setFixedSize(20, 20)
        row.addWidget(self.mark)
        self.value = QLabel("-")
        self.value.setObjectName("LeakStatValue")
        row.addWidget(self.value)
        label = QLabel(title)
        label.setObjectName("Muted")
        row.addWidget(label, 1)

    def set_color(self, color: str) -> None:
        self.mark.setPixmap(icon(self.icon_name, color).pixmap(QSize(18, 18), self.devicePixelRatioF()))


class Chip(QToolButton):
    def __init__(self, text: str, count: int, icon_name: str, color: str, parent=None):
        super().__init__(parent)
        self.setObjectName("LeakChip")
        self.value = text
        label = text if len(text) <= 48 else text[:46] + "..."
        self.setText(f"{label}  ×{count}" if count > 1 else label)
        self.setToolTip(text)
        self.setIcon(icon(icon_name, color))
        self.setIconSize(QSize(15, 15))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)


class DatabaseCard(QFrame):
    def __init__(self, panel, database, expanded: bool = False):
        super().__init__()
        self.panel = panel
        self.database = database
        self.setObjectName("LeakCard")
        self._built = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        header = QHBoxLayout()
        header.setSpacing(8)
        theme = panel.theme
        self.toggle = QToolButton()
        self.toggle.setObjectName("LeakToggle")
        self.toggle.setCheckable(True)
        self.toggle.setIcon(icon("chevron", theme["text_secondary_color"]))
        self.toggle.setIconSize(QSize(14, 14))
        self.toggle.toggled.connect(self._toggle)
        header.addWidget(self.toggle)
        header.addWidget(IconLabel("leak", theme["accent_color"], 18))
        title = QLabel(database.name)
        title.setObjectName("LeakCardTitle")
        title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        header.addWidget(title, 1)
        for category in database.categories[:8]:
            tone = theme.get(CATEGORY_TONES.get(category, "text_secondary") + "_color", theme["accent_color"])
            mark = IconLabel(_category_icon(category), tone, 14)
            mark.setToolTip(_t("lk_cat_" + category))
            header.addWidget(mark)
        if database.credentials_exposed:
            badge = QLabel(_t("lk_credentials_badge"))
            badge.setObjectName("LeakDanger")
            badge.setToolTip(_t("lk_credentials_tip"))
            header.addWidget(badge)
        count = QLabel(str(database.count))
        count.setObjectName("LeakBadge")
        count.setToolTip(_t("lk_records_in_db"))
        header.addWidget(count)
        layout.addLayout(header)
        if database.description:
            self.description = QLabel(database.description)
            self.description.setObjectName("Muted")
            self.description.setWordWrap(True)
            self.description.setTextFormat(Qt.TextFormat.PlainText)
            self.description.setMaximumHeight(36)
            layout.addWidget(self.description)
        else:
            self.description = None
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 4, 0, 0)
        self.body_layout.setSpacing(6)
        self.body.hide()
        layout.addWidget(self.body)
        for widget in (title,):
            widget.mousePressEvent = lambda _event: self.toggle.toggle()
        if expanded:
            self.toggle.setChecked(True)

    def _toggle(self, expanded: bool):
        if expanded and not self._built:
            self._built = True
            for index, record in enumerate(self.database.records):
                self.body_layout.addWidget(self.panel.record_widget(record, index + 1))
        self.body.setVisible(expanded)
        if self.description is not None:
            self.description.setMaximumHeight(16777215 if expanded else 36)
        self.toggle.setArrowType(Qt.ArrowType.NoArrow)
        self.toggle.setProperty("expanded", expanded)
        self.toggle.style().unpolish(self.toggle)
        self.toggle.style().polish(self.toggle)

    def matches(self, needle: str, category: str) -> bool:
        if category and category not in self.database.categories:
            return False
        if not needle:
            return True
        if needle in self.database.name.casefold() or needle in self.database.description.casefold():
            return True
        return any(needle in item.value.casefold() for record in self.database.records for item in record.fields)


def _category_icon(category: str) -> str:
    from laitoxx.features.osint.leakosint.report import icon_for

    return icon_for(category)


def panel_stylesheet(t: dict) -> str:
    radius = max(4, int(t.get("border_radius", 10)) + int(t.get("radius_delta", 0)))
    return f"""
            QFrame#LeakCard, QFrame#LeakProfileCard {{ background: {t["surface_raised_color"]};
                border: 1px solid {t["border_subtle_color"]}; border-radius: {radius}px; }}
            QFrame#LeakCard:hover {{ border-color: {t["border_strong_color"]}; }}
            QFrame#LeakRecord {{ background: {t["surface_work_color"]}; border: 1px solid {t["border_subtle_color"]};
                border-radius: {max(3, radius - 3)}px; }}
            QLabel#LeakCardTitle {{ font-weight: 700; font-size: 14px; color: {t["text_primary_color"]}; }}
            QLabel#LeakSectionTitle {{ font-weight: 700; color: {t["text_secondary_color"]}; }}
            QLabel#LeakFieldLabel {{ color: {t["text_secondary_color"]}; }}
            QLabel#LeakFieldValue {{ color: {t["text_primary_color"]}; }}
            QLabel#LeakMasked {{ color: {t["text_muted_color"]}; font-family: "{t.get("code_font_family", "Consolas")}"; }}
            QLabel#LeakBadge {{ background: {t["accent_soft_color"]}; color: {t["text_primary_color"]};
                border-radius: 9px; padding: 2px 9px; font-weight: 700; }}
            QLabel#LeakDanger {{ color: {t["danger_color"]}; border: 1px solid {t["danger_color"]};
                border-radius: 9px; padding: 1px 8px; font-size: 11px; }}
            QLabel#LeakRecordIndex {{ color: {t["text_muted_color"]}; font-size: 11px; font-weight: 700; }}
            QToolButton#LeakChip {{ background: {t["surface_work_color"]}; color: {t["text_primary_color"]};
                border: 1px solid {t["border_subtle_color"]}; border-radius: 13px; padding: 4px 10px; }}
            QToolButton#LeakChip:hover {{ border-color: {t["accent_color"]}; background: {t["accent_soft_color"]}; }}
            QToolButton#LeakChip::menu-indicator {{ image: none; width: 0; }}
            QToolButton#LeakToggle {{ background: transparent; border: none; }}
            QFrame#LeakStat {{ background: {t["surface_raised_color"]}; border: 1px solid {t["border_subtle_color"]};
                border-radius: {radius}px; }}
            QLabel#LeakStatValue {{ font-size: 17px; font-weight: 700; color: {t["text_primary_color"]}; }}
            """
