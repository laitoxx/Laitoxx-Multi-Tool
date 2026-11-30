import os

from .limits import PluginPermissions
from .lua_values import _lua_str as _lua_str
from .lua_values import _lua_table_to_dict as _lua_table_to_dict
from .lua_values import _lua_table_to_python as _lua_table_to_python
from .lua_values import _python_to_lua as _python_to_lua


class LuaPluginMeta:


    def __init__(self, filepath: str, meta: dict):
        self.filepath = filepath
        self.root_path = os.path.dirname(os.path.abspath(filepath))
        self.manifest_path = None
        self.id = meta.get("id", os.path.splitext(os.path.basename(filepath))[0])
        self.name = meta.get("name", self.id)
        self.description = meta.get("description", "")
        self.author = meta.get("author", "Unknown")
        self.version = meta.get("version", "1.0")
        self.plugin_type = meta.get("type", "search")
        self.config_schema = meta.get("config_schema")
        self.supported_os = meta.get("supported_os", [])
        try:
            self.permissions = PluginPermissions.from_manifest(meta.get("permissions"))
        except ValueError:
            # I fall back to the most restrictive policy when legacy metadata declares invalid permissions.
            self.permissions = PluginPermissions(network=False, filesystem="none")
        self.enabled = True
        self.config_values: dict = {}
