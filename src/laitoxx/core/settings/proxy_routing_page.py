from PyQt6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QLabel, QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget

from laitoxx.core.localization.i18n import translator

from .network_policy import normalize_routing


class ProxyRoutingPage(QWidget):
    def __init__(self, data=None, parent=None):
        super().__init__(parent)
        data = normalize_routing(data)
        self.fields = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.defaults = QCheckBox(translator.get("proxy_default_bypass"))
        self.defaults.setChecked(data["bypass_defaults"])
        layout.addWidget(self.defaults)
        note = QLabel(translator.get("proxy_rule_help"))
        note.setWordWrap(True)
        layout.addWidget(note)
        tabs = QTabWidget()
        for scope in ("application", "plugins"):
            page, form = QWidget(), QFormLayout()
            page.setLayout(form)
            rules = data if scope == "application" else data["plugins"]
            if scope == "plugins":
                self.mode = QComboBox()
                for value in ("inherit", "proxy", "direct"):
                    self.mode.addItem(translator.get("proxy_mode_" + value), value)
                self.mode.setCurrentIndex(self.mode.findData(rules["mode"]))
                form.addRow(translator.get("proxy_plugin_mode"), self.mode)
            for field in ("proxy_domains", "direct_domains", "proxy_networks", "direct_networks"):
                editor = QPlainTextEdit("\n".join(rules[field]))
                editor.setMaximumHeight(58)
                editor.setPlaceholderText("203.0.113.0/24\n2001:db8::/32" if "networks" in field else "example.org\n.ru")
                self.fields[scope, field] = editor
                form.addRow(translator.get("proxy_" + field), editor)
            tabs.addTab(page, translator.get("proxy_scope_" + scope))
        layout.addWidget(tabs)

    def value(self):
        data = {"bypass_defaults": self.defaults.isChecked(), "plugins": {"mode": self.mode.currentData()}}
        for (scope, field), editor in self.fields.items():
            target = data if scope == "application" else data["plugins"]
            target[field] = editor.toPlainText()
        return normalize_routing(data)
