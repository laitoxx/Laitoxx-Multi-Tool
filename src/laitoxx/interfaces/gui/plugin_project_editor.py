import json
import re
from pathlib import Path

from PyQt6.QtWidgets import QComboBox, QFileDialog, QInputDialog, QMessageBox, QPushButton

from laitoxx.app.plugins.packages import inside, save_project, validate_manifest


class PluginProjectMixin:
    def _project_toolbar(self, toolbar):
        self.project_root, self.project_buffers, self.project_file = None, {}, ""
        self.project_files = QComboBox()
        self.project_files.setMinimumWidth(180)
        self.project_files.currentTextChanged.connect(self._switch_project_file)
        toolbar.addWidget(self.project_files)
        self.btn_project_open = QPushButton(self.translator.get("plugin_open_project"))
        self.btn_project_open.clicked.connect(self._open_project)
        toolbar.addWidget(self.btn_project_open)
        self.btn_module = QPushButton(self.translator.get("plugin_add_module"))
        self.btn_module.clicked.connect(self._add_module)
        self.btn_module.setEnabled(False)
        toolbar.addWidget(self.btn_module)

    def _capture_project_file(self):
        if self.project_file:
            self.project_buffers[self.project_file] = self.editor.toPlainText()

    def _switch_project_file(self, name):
        self._capture_project_file()
        self.project_file = name
        if name in self.project_buffers:
            self.editor.setPlainText(self.project_buffers[name])
            self._current_filename = name

    def _list_project_files(self, current="main.lua"):
        self.project_file = ""
        self.project_files.blockSignals(True)
        self.project_files.clear()
        self.project_files.addItems(sorted(self.project_buffers))
        self.project_files.setCurrentText(current)
        self.project_files.blockSignals(False)
        self._switch_project_file(current)
        self.btn_module.setEnabled(True)
        self.stacked_widget.setCurrentIndex(1)

    def _go_to_editor(self):
        if not self.meta_modular.isChecked():
            return super()._go_to_editor()
        name = self.meta_name.text().strip()
        if not name:
            return
        plugin_id = re.sub(r"[^a-zA-Z0-9_]", "_", name).lower().strip("_") or "my_plugin"
        data = {"id": plugin_id, "name": name, "version": "1.0.0", "entry": "main.lua",
                "author": self.meta_author.text().strip() or "Unknown", "type": self.meta_type.currentData(),
                "description": self.meta_description.toPlainText(), "config_schema": []}
        self.project_root = None
        data["supported_os"] = [name for name, box in self.os_checks.items() if box.isChecked()]
        self.project_buffers = {
            "plugin.json": json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            "main.lua": 'local ltx = require("ltx")\nlocal normalize = require("lib.normalize")\n\nreturn function(query, options)\n    ltx.log("Processing input")\n    return { query = normalize.trim(query) }\nend\n',
            "lib/normalize.lua": 'local M = {}\n\nfunction M.trim(value)\n    return tostring(value):match("^%s*(.-)%s*$")\nend\n\nreturn M\n',
        }
        self._list_project_files()

    def _open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, self.translator.get("plugin_open_project"), "lua_plugins", "Plugin manifest (plugin.json)")
        if path:
            self._load_file(path)

    def _load_file(self, filepath):
        path = Path(filepath).resolve()
        if path.is_dir():
            path = path / "plugin.json"
        manifest = next((parent / "plugin.json" for parent in (path.parent, *list(path.parents)[:4]) if (parent / "plugin.json").is_file()), None)
        if manifest is None:
            self.project_root, self.project_buffers, self.project_file = None, {}, ""
            self.project_files.clear()
            self.btn_module.setEnabled(False)
            return super()._load_file(str(path))
        try:
            from laitoxx.app.plugins.packages import read_manifest
            meta = read_manifest(manifest)
            root = manifest.parent
            files = [manifest, *sorted(root.rglob("*.lua"))]
            if len(files) > 129 or sum(file.stat().st_size for file in files) > 8_000_000:
                raise ValueError("Plugin project exceeds editor limits")
            self.project_buffers = {str(file.relative_to(root)).replace("\\", "/"): inside(root, file).read_text(encoding="utf-8") for file in files}
            self.project_root, self.plugin_path = root, meta.filepath
            self._list_project_files(str(Path(meta.filepath).relative_to(root)).replace("\\", "/"))
        except (OSError, ValueError) as error:
            self.issues_area.setPlainText(str(error))

    def _add_module(self):
        name, ok = QInputDialog.getText(self, self.translator.get("plugin_add_module"), self.translator.get("plugin_module_name"))
        if not ok or not name:
            return
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*", name):
            self.issues_area.setPlainText(self.translator.get("plugin_module_invalid"))
            return
        relative = name.replace(".", "/") + ".lua"
        if relative in self.project_buffers or name == "ltx" or name.startswith("ltx."):
            self.issues_area.setPlainText(self.translator.get("plugin_module_exists"))
            return
        self._capture_project_file()
        self.project_buffers[relative] = "local M = {}\n\nreturn M\n"
        self._list_project_files(relative)

    def _project_errors(self):
        from .plugin_syntax_check import check_lua_syntax
        self._capture_project_file()
        errors = []
        try:
            manifest = json.loads(self.project_buffers["plugin.json"])
            validate_manifest(manifest)
            if manifest.get("entry", "main.lua") not in self.project_buffers:
                raise ValueError("Entry file is missing from the project")
        except (ValueError, AttributeError) as error:
            errors.append("plugin.json: " + str(error))
        for name, source in self.project_buffers.items():
            if name.endswith(".lua"):
                errors.extend(f"{name}:{item['line']}: {item['message']}" for item in check_lua_syntax(source) if item["severity"] == "error")
        return errors

    def _check_syntax(self):
        if not self.project_buffers:
            return super()._check_syntax()
        self.issues_area.setPlainText("\n".join(self._project_errors()) or self.translator.get("plugin_syntax_ok"))

    def _save_plugin(self):
        if not self.project_buffers:
            return super()._save_plugin()
        errors = self._project_errors()
        if errors:
            self.issues_area.setPlainText("\n".join(errors))
            return
        try:
            manifest = json.loads(self.project_buffers["plugin.json"])
            root = self.project_root
            if root is None:
                parent = QFileDialog.getExistingDirectory(self, self.translator.get("plugin_project_location"), "lua_plugins")
                if not parent:
                    return
                root = inside(parent, manifest["id"])
                root.mkdir(exist_ok=False)
            save_project(root, self.project_buffers)
            self.project_root, self.plugin_path = root, str(inside(root, manifest.get("entry", "main.lua")))
            self.accept()
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, self.translator.get("plugin_save_error"), str(error))
