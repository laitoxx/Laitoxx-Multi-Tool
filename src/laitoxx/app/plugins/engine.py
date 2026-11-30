import contextlib
import json
import logging
import platform
import threading
from collections.abc import Callable

try:
    from lupa import LuaError, LuaRuntime
except ImportError:
    LuaRuntime = None
    LuaError = Exception
try:
    from lupa import LuaMemoryError
except ImportError:
    LuaMemoryError = None

from laitoxx.core.settings.network_manager import network_scope

from .discovery import (
    _load_plugin_meta as _load_plugin_meta,
)
from .discovery import (
    apply_settings_to_plugins as apply_settings_to_plugins,
)
from .discovery import (
    discover_lua_plugins as discover_lua_plugins,
)
from .discovery import (
    load_lua_plugin_settings as load_lua_plugin_settings,
)
from .discovery import (
    save_lua_plugin_settings as save_lua_plugin_settings,
)
from .host_api_graph import GraphHostMixin
from .host_api_http import HttpHostMixin
from .host_api_services import ServiceHostMixin, apply_system_trust
from .host_api_username import UsernameHostMixin
from .limits import PluginBudgetExceeded, PluginLimits, RunBudget
from .lua_values import _lua_str as _lua_str
from .lua_values import _lua_table_to_dict as _lua_table_to_dict
from .lua_values import _lua_table_to_python as _lua_table_to_python
from .lua_values import _python_to_lua as _python_to_lua
from .models import LuaPluginMeta as LuaPluginMeta
from .module_loader import ModuleLoader
from .sandbox import _create_sandbox_env as _create_sandbox_env
from .sandbox import install_instruction_hook, remove_instruction_hook


class HostAPI(HttpHostMixin, GraphHostMixin, UsernameHostMixin, ServiceHostMixin):


    def __init__(
        self,
        plugin_meta: LuaPluginMeta,
        lua: "LuaRuntime",
        output_callback: Callable[[str], None] | None = None,
        budget: RunBudget | None = None,
    ):
        self._meta = plugin_meta
        self._lua = lua
        self._raw_output = output_callback or (lambda msg: None)
        self._plugin_dir = plugin_meta.root_path
        self._cache: dict = {}
        self._budget = budget or RunBudget()
        from laitoxx.core.settings.network_manager import new_session

        self._session = new_session(scope="plugin")
        apply_system_trust(self._session)


def _attribute_filter(obj, name, setting):
    if setting or not isinstance(obj, HostAPI) or str(name).startswith("_") or not callable(getattr(obj, str(name), None)):
        raise AttributeError("Plugin access to this Python attribute is disabled")
    return name


def _failure(plugin, error, budget):
    reason = budget.reason()
    if reason:
        return f"Plugin '{plugin.name}' stopped by the sandbox: {reason}"
    if LuaMemoryError is not None and isinstance(error, LuaMemoryError):
        return f"Plugin '{plugin.name}' stopped by the sandbox: memory limit of {budget.limits.memory_bytes // 1_000_000} MB exceeded"
    if isinstance(error, PluginBudgetExceeded):
        return f"Plugin '{plugin.name}' stopped by the sandbox: {error}"
    if isinstance(error, LuaError):
        return f"Lua Error in plugin '{plugin.name}': {error}"
    return f"Error running plugin '{plugin.name}': {error}"


def run_lua_plugin(
    plugin: LuaPluginMeta,
    function_name: str,
    query: str = "",
    options: dict = None,
    output_callback: Callable[[str], None] = None,
    graph_callback: Callable[[str], None] = None,
    cancel_event: threading.Event | None = None,
    limits: PluginLimits | None = None,
) -> str | None:

    if LuaRuntime is None:
        if output_callback:
            output_callback("Error: lupa is not installed. Run: pip install lupa")
        return None

    current_os = {"Darwin": "macOS"}.get(platform.system(), platform.system())
    if plugin.supported_os and current_os not in plugin.supported_os:
        if output_callback:
            output_callback("Unsupported operating system: " + current_os)
        return None

    limits = limits or PluginLimits()
    budget = RunBudget(limits, cancel_event)
    lua = LuaRuntime(unpack_returned_tuples=True, register_eval=False, register_builtins=False,
                     attribute_filter=_attribute_filter, max_memory=limits.memory_bytes)
    host = HostAPI(plugin, lua, output_callback, budget)
    env = _create_sandbox_env(lua, host, limits)
    install_instruction_hook(lua, budget.tick)

    try:
        loader = ModuleLoader(lua, env, plugin.root_path)
        with network_scope("plugin"):
            plugin_table = loader.execute(plugin.filepath)
        if lua.eval("type")(plugin_table) == "function":
            plugin_table = lua.table_from({function_name: plugin_table})

        if plugin_table is None or not hasattr(plugin_table, "__getitem__"):
            if output_callback:
                output_callback("Error: Plugin did not return a valid table.")
            return None


        func = plugin_table[function_name]
        if func is None:
            if output_callback:
                output_callback(f"Error: Plugin does not define function '{function_name}'.")
            return None


        opts = _python_to_lua(lua, options or {})


        with network_scope("plugin"):
            result = func(str(query), opts)
        budget.check()
        if isinstance(result, tuple):
            result, error = result[:2]
            if result is None and error:
                raise ValueError(str(error))


        if graph_callback and hasattr(host, "_saved_graph_paths"):
            for gpath in host._saved_graph_paths:
                graph_callback(gpath)


        if result is None:
            return None


        if hasattr(result, "items"):
            converted = _lua_table_to_python(result)
            text = json.dumps(converted, indent=2, ensure_ascii=False)
        else:
            text = str(result)
        if len(text) > limits.output_bytes:
            text = text[:limits.output_bytes] + "\n[sandbox] Plugin result truncated at the output limit."
        return text

    except Exception as e:
        msg = _failure(plugin, e, budget)
        logging.error(msg, exc_info=not isinstance(e, (LuaError, PluginBudgetExceeded)))
        if output_callback:
            output_callback(msg)
        return None

    finally:
        with contextlib.suppress(Exception):
            remove_instruction_hook(lua)
        host._session.close()
