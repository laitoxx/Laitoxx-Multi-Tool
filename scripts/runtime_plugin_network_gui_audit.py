import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QSize
from PyQt6.QtGui import QImageReader
from PyQt6.QtWidgets import QApplication

from laitoxx.app.plugins.packages import read_manifest
from laitoxx.core.settings.proxy_routing_page import ProxyRoutingPage
from laitoxx.interfaces.gui.plugin_builder import PluginBuilderWindow
from laitoxx.interfaces.gui.startup_window import StartupWindow
from laitoxx.interfaces.gui.vector_icons import icon


def main():
    app = QApplication(["plugin-network-gui-audit"])
    with tempfile.TemporaryDirectory() as directory:
        builder = PluginBuilderWindow()
        builder.meta_name.setText("Modular test")
        builder._go_to_editor()
        builder.editor.setPlainText('return function(q) return "edited:" .. q end')
        builder.project_files.setCurrentText("lib/normalize.lua")
        builder.project_files.setCurrentText("main.lua")
        assert '"edited:"' in builder.editor.toPlainText()
        with patch("laitoxx.interfaces.gui.plugin_project_editor.QInputDialog.getText", return_value=("lib.extra", True)):
            builder._add_module()
        assert "lib.extra".replace(".", "/") + ".lua" in builder.project_buffers
        assert not builder._project_errors()
        with patch("laitoxx.interfaces.gui.plugin_project_editor.QFileDialog.getExistingDirectory", return_value=directory):
            builder._save_plugin()
        manifest = Path(directory) / "modular_test/plugin.json"
        assert read_manifest(manifest).id == "modular_test"
        loaded = PluginBuilderWindow(plugin_path=str(manifest))
        assert "lib/extra.lua" in loaded.project_buffers
        loaded.project_files.setCurrentText("plugin.json")
        loaded.editor.setPlainText(json.dumps({"id": "bad", "entry": "../outside.lua"}))
        assert loaded._project_errors()
        loaded.close()
        builder.close()
    page = ProxyRoutingPage()
    page.fields["application", "proxy_domains"].setPlainText("*.example.org\n.ru")
    page.fields["plugins", "direct_networks"].setPlainText("2001:db8::1/32")
    rules = page.value()
    assert rules["proxy_domains"] == ["example.org", "ru"]
    assert rules["plugins"]["direct_networks"] == ["2001:db8::/32"]
    page.fields["plugins", "direct_networks"].setPlainText("invalid")
    try:
        page.value()
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid CIDR accepted")
    splash = StartupWindow()
    splash.show()
    splash.append_log("Plugin modules and proxy routing are ready")
    app.processEvents()
    splash.grab().save("/tmp/laitoxx-startup-preview.png")
    icon("brand", "#c4b5fd").pixmap(QSize(256, 256)).save("/tmp/laitoxx-brand-preview.png")
    splash.close()
    with patch("laitoxx.interfaces.gui.startup_window.QImageReader", return_value=QImageReader()):
        fallback = StartupWindow()
        assert fallback._background.isNull()
        fallback.close()
    page.close()
    print("PASS modular editor roundtrip, file buffers, manifest validation, proxy rules and splash fallback")


if __name__ == "__main__":
    main()
