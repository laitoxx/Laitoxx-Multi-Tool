import json
import re
from pathlib import Path

from .limits import PluginPermissions
from .models import LuaPluginMeta

_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}\Z")


def inside(root, relative):
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Plugin path escapes its project directory")
    return path


def validate_manifest(data):
    if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not _ID.fullmatch(data["id"]):
        raise ValueError("Plugin manifest needs a valid id")
    for key in ("name", "description", "author", "version", "entry", "type"):
        if key in data and not isinstance(data[key], str):
            raise ValueError(f"Manifest {key} must be a string")
    entry = data.get("entry", "main.lua")
    if Path(entry).is_absolute() or ".." in Path(entry).parts or Path(entry).suffix != ".lua":
        raise ValueError("Entry must be a relative Lua path inside the project")
    if data.get("type", "search") not in {"search", "processor", "formatter", "passive_scanner", "utility"}:
        raise ValueError("Unsupported plugin type")
    platforms = data.get("supported_os", [])
    if not isinstance(platforms, list) or any(item not in ("Windows", "Linux", "macOS") for item in platforms):
        raise ValueError("supported_os must list Windows, Linux or macOS")
    PluginPermissions.from_manifest(data.get("permissions"))
    schema = data.get("config_schema", [])
    if not isinstance(schema, list) or any(not isinstance(item, dict) or not isinstance(item.get("key"), str) or not item["key"] for item in schema):
        raise ValueError("config_schema must contain keyed fields")
    if len({item["key"] for item in schema}) != len(schema):
        raise ValueError("Duplicate configuration keys")
    return data


def read_manifest(path):
    path = Path(path).resolve()
    if path.stat().st_size > 128000:
        raise ValueError("Plugin manifest exceeds 128 KB")
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_manifest(data)
    entry = inside(path.parent, data.get("entry", "main.lua"))
    if not entry.is_file():
        raise ValueError("Plugin entry must be an existing Lua file inside the project")
    meta = LuaPluginMeta(str(entry), data)
    meta.root_path, meta.manifest_path = str(path.parent), str(path)
    return meta


def create_project(directory, metadata):
    root = Path(directory)
    plugin_id = str(metadata.get("id", root.name))
    if not _ID.fullmatch(plugin_id):
        raise ValueError("Invalid plugin id")
    data = {"id": plugin_id, "name": metadata.get("name", plugin_id), "version": "1.0.0",
            "description": metadata.get("description", ""), "author": metadata.get("author", "Unknown"),
            "type": metadata.get("type", "search"), "entry": "main.lua", "config_schema": metadata.get("config_schema", [])}
    data["supported_os"] = metadata.get("supported_os", [])
    validate_manifest(data)
    root.mkdir(parents=True, exist_ok=False)
    (root / "plugin.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (root / "lib").mkdir()
    (root / "main.lua").write_text('local normalize = require("lib.normalize")\n\nreturn function(query, options)\n    return { query = normalize.trim(query), version = host:get_tool_version() }\nend\n', encoding="utf-8")
    (root / "lib/normalize.lua").write_text('local M = {}\n\nfunction M.trim(value)\n    return tostring(value):match("^%s*(.-)%s*$")\nend\n\nreturn M\n', encoding="utf-8")
    return read_manifest(root / "plugin.json")


def save_project(root, buffers):
    import tempfile

    root = Path(root)
    data = validate_manifest(json.loads(buffers["plugin.json"]))
    if data.get("entry", "main.lua") not in buffers:
        raise ValueError("Entry file is missing from the project")
    if len(buffers) > 129 or sum(len(value.encode("utf-8")) for value in buffers.values()) > 8_000_000:
        raise ValueError("Plugin project exceeds 128 modules or 8 MB")
    targets = {name: inside(root, name) for name in buffers}
    with tempfile.TemporaryDirectory(prefix=".ltx-save-", dir=root) as directory:
        staged = {}
        for index, (name, source) in enumerate(buffers.items()):
            path = Path(directory) / str(index)
            path.write_text(source, encoding="utf-8")
            staged[name] = path
        # I stage every file before replacing sources and publish the manifest last.
        for name in sorted(buffers, key=lambda item: item == "plugin.json"):
            target = targets[name]
            target.parent.mkdir(parents=True, exist_ok=True)
            staged[name].replace(target)
