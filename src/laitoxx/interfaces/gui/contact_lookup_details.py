from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.contact_lookup.parsing import safe_url
from laitoxx.features.osint.contact_lookup.presentation import reason_text, status_text


class ContactDetails(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        profile_widget = QWidget()
        self.profile_area = QVBoxLayout(profile_widget)
        self.profile_scroll = QScrollArea()
        self.profile_scroll.setWidgetResizable(True)
        self.profile_scroll.setWidget(profile_widget)
        self.profile_scroll.setMaximumHeight(290)
        self.profile_scroll.hide()
        layout.addWidget(self.profile_scroll)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        layout.addWidget(self.text, 1)
        self.current = None
        self.avatars = {}

    def clear(self):
        self.current = None
        self.avatars.clear()
        self.profile_scroll.hide()
        self.text.clear()
        self._clear_profiles()

    def _clear_profiles(self):
        while self.profile_area.count():
            item = self.profile_area.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def show_result(self, result):
        self.current = result
        lines = [result["source"], status_text(result["status"]), reason_text(result["reason"]),
                 result["query"], result["url"], result.get("checked_at", "")]
        if result.get("final_url") and result["final_url"] != result["url"]:
            lines.append(result["final_url"])
        if result.get("http_status"):
            lines.append(f"HTTP {result['http_status']}")
        lines.extend(["", *result.get("information", [])])
        for item in result.get("evidence", []):
            url = item.get("url")
            if url and url != result["url"]:
                lines.append(url)
        self.text.setPlainText("\n".join(dict.fromkeys(lines)))
        self._clear_profiles()
        self.profile_scroll.setVisible(bool(result.get("profiles")))
        self.profile_scroll.setFixedHeight(min(290, 150 * len(result.get("profiles", []))))
        for index, profile in enumerate(result.get("profiles", [])[:8]):
            self.profile_area.addWidget(self._profile_card(profile, result["source_id"], index))

    def _profile_card(self, profile, source, index):
        frame = QFrame()
        frame.setObjectName("MetricCard")
        row = QHBoxLayout(frame)
        picture = QLabel()
        picture.setFixedSize(72, 72)
        picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        data = self.avatars.get((source, index))
        if data:
            pixmap = QPixmap()
            pixmap.loadFromData(data, "PNG")
            picture.setPixmap(pixmap.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))
        else:
            picture.setText(translator.get("contact_no_avatar"))
            picture.setWordWrap(True)
        row.addWidget(picture)
        name = QLabel(str(profile.get("name") or profile.get("username") or ""))
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setWordWrap(True)
        row.addWidget(name, 1)
        url = safe_url(profile.get("url"))
        button = QPushButton(translator.get("contact_open_profile"))
        button.setEnabled(bool(url))
        button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
        row.addWidget(button)
        association = QLabel(translator.get("contact_association_" + profile.get("association", "source_search_result")))
        association.setWordWrap(True)
        association.setTextFormat(Qt.TextFormat.PlainText)

        column = QVBoxLayout()
        column.addWidget(frame)
        column.addWidget(association)
        wrapper = QWidget()
        wrapper.setLayout(column)
        return wrapper

    def set_avatar(self, source, index, data):
        self.avatars[(source, index)] = data
        if self.current and self.current["source_id"] == source:
            self.show_result(self.current)
