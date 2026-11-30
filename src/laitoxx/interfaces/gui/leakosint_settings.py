from __future__ import annotations

import os

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.leakosint.config import ENV_TOKEN, LANGUAGES, estimated_price, load_config, save_config

from .design_system import build_workspace_qss, resolved_theme
from .secondary_windows import polish_window
from .vector_icons import icon


def _t(key: str, **kwargs) -> str:
    return translator.get(key, **kwargs)


class LeakOsintSettingsForm(QWidget):
    saved = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        config = load_config()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        header = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(icon("leak", resolved_theme({})["accent_color"]).pixmap(QSize(28, 28)))
        header.addWidget(mark)
        title = QLabel("LeakOSINT")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        header.addWidget(title)
        header.addStretch()
        self.state = QLabel()
        header.addWidget(self.state)
        layout.addLayout(header)

        intro = QLabel(_t("lk_settings_intro"))
        intro.setWordWrap(True)
        intro.setObjectName("Muted")
        layout.addWidget(intro)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setSpacing(10)
        self.token = QLineEdit(config.token)
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText("123456789:AbCdEfGh")
        reveal = QAction(icon("eye"), _t("lk_settings_show"), self.token)
        reveal.setCheckable(True)
        reveal.toggled.connect(
            lambda shown: self.token.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        )
        self.token.addAction(reveal, QLineEdit.ActionPosition.TrailingPosition)
        form.addRow(_t("lk_settings_token") + ":", self.token)
        self.limit = QSpinBox()
        self.limit.setRange(100, 10000)
        self.limit.setSingleStep(100)
        self.limit.setValue(config.limit)
        self.limit.valueChanged.connect(self._update_price)
        form.addRow(_t("lk_settings_limit") + ":", self.limit)
        self.lang = QComboBox()
        for code in LANGUAGES:
            self.lang.addItem(code, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(config.lang)))
        form.addRow(_t("lk_settings_lang") + ":", self.lang)
        layout.addLayout(form)

        self.use_email = QCheckBox(_t("lk_settings_use_email"))
        self.use_email.setChecked(config.use_in_email)
        self.use_phone = QCheckBox(_t("lk_settings_use_phone"))
        self.use_phone.setChecked(config.use_in_phone)
        self.geocode = QCheckBox(_t("lk_settings_geocode"))
        self.geocode.setChecked(config.geocode_addresses)
        for box in (self.use_email, self.use_phone, self.geocode):
            layout.addWidget(box)

        info = QFrame()
        info.setObjectName("MetricCard")
        info_layout = QVBoxLayout(info)
        self.price = QLabel()
        self.price.setWordWrap(True)
        info_layout.addWidget(self.price)
        privacy = QLabel(_t("lk_settings_privacy"))
        privacy.setWordWrap(True)
        privacy.setObjectName("Muted")
        info_layout.addWidget(privacy)
        consent = QLabel(_t("lk_settings_consent"))
        consent.setWordWrap(True)
        consent.setObjectName("Muted")
        info_layout.addWidget(consent)
        if os.getenv(ENV_TOKEN):
            env = QLabel(_t("lk_settings_env", name=ENV_TOKEN))
            env.setObjectName("Muted")
            env.setWordWrap(True)
            info_layout.addWidget(env)
        layout.addWidget(info)

        buttons = QHBoxLayout()
        buttons.addStretch()
        remove = QPushButton(_t("lk_settings_remove"))
        remove.setProperty("variant", "danger")
        remove.clicked.connect(self.remove_key)
        save = QPushButton(_t("lk_settings_save"))
        save.setProperty("variant", "primary")
        save.clicked.connect(self.save)
        buttons.addWidget(remove)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        layout.addStretch()
        self._update_state()
        self._update_price()

    def _update_state(self) -> None:
        config = load_config()
        if config.configured:
            left = "?" if config.requests_left is None else config.requests_left
            self.state.setText(_t("lk_settings_active", left=left))
        else:
            self.state.setText(_t("lk_settings_inactive"))

    def _update_price(self) -> None:
        limit = self.limit.value()
        self.price.setText(
            _t(
                "lk_settings_price",
                one=f"{estimated_price('x' * 6, limit):.4f}",
                three=f"{estimated_price('aaaa bbbb cccc', limit):.4f}",
            )
        )

    def save(self) -> None:
        token = self.token.text().strip()
        if token and (":" not in token or len(token) < 8):
            QMessageBox.warning(self, "LeakOSINT", _t("lk_settings_bad_token"))
            return
        config = load_config()
        if token != config.token:
            config.requests_left = None
        config.token = token
        config.limit = self.limit.value()
        config.lang = self.lang.currentData()
        config.use_in_email = self.use_email.isChecked()
        config.use_in_phone = self.use_phone.isChecked()
        config.geocode_addresses = self.geocode.isChecked()
        save_config(config)
        self._update_state()
        self.saved.emit()

    def remove_key(self) -> None:
        if QMessageBox.question(self, "LeakOSINT", _t("lk_settings_remove_confirm")) != QMessageBox.StandardButton.Yes:
            return
        self.token.clear()
        config = load_config()
        config.token = ""
        config.requests_left = None
        save_config(config)
        self._update_state()
        self.saved.emit()


class LeakOsintSettingsDialog(QDialog):
    def __init__(self, parent=None, theme_data=None):
        super().__init__(parent)
        self.setWindowTitle(_t("lk_settings_title"))
        self.resize(560, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        self.form = LeakOsintSettingsForm(self)
        self.form.saved.connect(self.accept)
        layout.addWidget(self.form)
        theme = theme_data or {}
        self.setStyleSheet(build_workspace_qss(theme))
        polish_window(self, theme)
