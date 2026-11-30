import json
import logging
import os
from pathlib import Path

from laitoxx.core.settings.paths import LUA_PLUGIN_SETTINGS_FILE, PROJECT_ROOT

try:
    from lupa import LuaError, LuaRuntime
except ImportError:
    LuaRuntime = None
    LuaError = Exception


LUA_PLUGIN_DIR = PROJECT_ROOT / "lua_plugins"
# I rename bundled plugins for display only, so their source files stay untouched.
DISPLAY_NAMES = {
    "ioc_extractor": ("Clue Finder", "Finds addresses, links, contacts, wallets and files mentioned in any text."),
    "github_chronolocation": ("GitHub Profile Search", "Finds a GitHub user's time zone, hidden emails, co-authors and other accounts."),
    "leakosint_search": ("LeakOSINT Search", "Search leaked databases by email, phone, car number or full name and show how the results connect."),
}


from .limits import PluginLimits, RunBudget
from .lua_values import _lua_str as _lua_str
from .lua_values import _lua_table_to_dict as _lua_table_to_dict
from .lua_values import _lua_table_to_python as _lua_table_to_python
from .lua_values import _python_to_lua as _python_to_lua
from .models import LuaPluginMeta
from .sandbox import create_base_env, install_instruction_hook, remove_instruction_hook


def _load_plugin_meta(filepath: str) -> LuaPluginMeta | None:

    path = Path(filepath)
    if path.is_dir() or path.name == "plugin.json":
        from .packages import read_manifest
        try:
            return read_manifest(path / "plugin.json" if path.is_dir() else path)
        except (OSError, ValueError, TypeError) as error:
            logging.error("Invalid plugin manifest %s: %s", path, error)
            return None
    if LuaRuntime is None:
        return None

    try:
        lua = LuaRuntime(unpack_returned_tuples=True, register_eval=False, register_builtins=False, max_memory=8_000_000)
        if Path(filepath).stat().st_size > 2_000_000:
            raise ValueError("Plugin source exceeds 2 MB")
        with open(filepath, encoding="utf-8") as f:
            source = f.read()


        extract = lua.eval("""
        function(source, env)
            local fn, err = load(source, "plugin_meta", "t", env)
            if not fn then return nil, err end
            local ok, result = pcall(fn)
            if not ok then return nil, result end
            if type(result) ~= "table" then return nil, "plugin must return a table" end
            return result
        end
        """)
        budget = RunBudget(PluginLimits(wall_seconds=5, instructions=1_000_000))
        env = create_base_env(lua, budget.limits, budget.reason)
        install_instruction_hook(lua, budget.tick, 10_000)
        try:
            result = extract(source, env)
        finally:
            remove_instruction_hook(lua)

        if result is None:
            return None

        meta = _lua_table_to_python(result)
        if not isinstance(meta, dict):
            return None

        return LuaPluginMeta(filepath, meta)
    except Exception as e:
        logging.error(f"Failed to load Lua plugin meta from {filepath}: {e}")
        return None


def discover_lua_plugins(base_dir: str | Path = LUA_PLUGIN_DIR) -> list[LuaPluginMeta]:

    plugins = []
    if not os.path.isdir(base_dir):
        return plugins
    for name in sorted(os.listdir(base_dir)):
        if name.startswith("_") or not (name.endswith(".lua") or (Path(base_dir) / name / "plugin.json").is_file()):
            continue
        filepath = os.path.join(base_dir, name)
        meta = _load_plugin_meta(filepath)
        if meta and meta.id in DISPLAY_NAMES:
            meta.name, meta.description = DISPLAY_NAMES[meta.id]
        if meta and meta.id not in {item.id for item in plugins}:
            plugins.append(meta)
        elif meta:
            logging.error("Duplicate Lua plugin id: %s", meta.id)
    return plugins


def load_lua_plugin_settings() -> dict:

    if LUA_PLUGIN_SETTINGS_FILE.exists():
        try:
            with LUA_PLUGIN_SETTINGS_FILE.open(encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_lua_plugin_settings(settings: dict):
    LUA_PLUGIN_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LUA_PLUGIN_SETTINGS_FILE.open("w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)


def apply_settings_to_plugins(plugins: list[LuaPluginMeta], settings: dict):

    for p in plugins:
        ps = settings.get(p.id, {})
        p.enabled = ps.get("enabled", True)
        p.config_values = {field["key"]: field.get("default") for field in p.config_schema or []}
        p.config_values.update(ps.get("config", {}))
