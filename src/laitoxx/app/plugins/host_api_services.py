import base64
import hashlib
import json
import logging
import os
import time
import urllib.parse

from laitoxx import __version__
from laitoxx.core.settings.network_tls import apply_system_trust as apply_system_trust

try:
    import truststore
except ImportError:
    truststore = None

from .lua_values import _lua_str, _lua_table_to_python, _python_to_lua

_PROTECTED_SUFFIXES = {".lua", ".luac", ".dll", ".so", ".dylib", ".exe", ".bat", ".cmd", ".ps1", ".sh", ".py", ".pyw"}


class ServiceHostMixin:
    def _output(self, msg):

        if isinstance(msg, bytes):
            msg = msg.decode("utf-8", errors="replace")
        accepted = self._budget.take_output(str(msg))
        if accepted is not None:
            self._raw_output(accepted)

    def log(self, message, level="info"):

        message = _lua_str(message)
        level = _lua_str(level).lower()
        log_fn = getattr(logging, level, logging.info)
        log_fn(f"[LuaPlugin:{self._meta.id}] {message}")
        self._output(f"[{level.upper()}] {message}")

    def print(self, *args):

        text = " ".join(_lua_str(a) for a in args)
        self._output(text)

    def json_decode(self, text):

        try:
            obj = json.loads(str(text))
            return _python_to_lua(self._lua, obj)
        except Exception as e:
            return None, str(e)

    def json_encode(self, lua_table):

        try:
            obj = _lua_table_to_python(lua_table)
            return json.dumps(obj, ensure_ascii=False)
        except Exception as e:
            return None, str(e)

    def read_file(self, path):

        try:
            full = self._safe_path(str(path), "read")
            if os.path.getsize(full) > self._budget.limits.file_read_bytes:
                raise ValueError("File exceeds the plugin read limit")
            with open(full, encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            self._budget.check()
            return None, str(e)

    def write_file(self, path, content):

        try:
            full = self._safe_path(str(path), "write")
            if os.path.splitext(full)[1].lower() in _PROTECTED_SUFFIXES or os.path.basename(full).lower() == "plugin.json":
                raise PermissionError("Plugins cannot modify their own code or manifest")
            data = str(content).encode("utf-8")
            self._budget.take_write(full, len(data))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(data)
            return True
        except Exception as e:
            self._budget.check()
            return None, str(e)

    def file_exists(self, path):

        try:
            return os.path.exists(self._safe_path(str(path), "read"))
        except Exception:
            return False

    def _safe_path(self, path: str, access: str) -> str:

        from .packages import inside

        mode = self._meta.permissions.filesystem
        if mode == "none" or (access == "write" and mode != "write"):
            raise PermissionError(f"Plugin manifest does not permit file {access} access")
        return str(inside(self._plugin_dir, path))

    def get_config(self, key):

        value = self._meta.config_values.get(str(key))

        if isinstance(value, float) and value == int(value):
            schema = self._meta.config_schema or []
            for field in schema:
                if field.get("key") == str(key) and field.get("type") == "number":
                    return int(value)
        return value

    def get_all_config(self):

        return _python_to_lua(self._lua, self._meta.config_values)

    def hash(self, text, algorithm="sha256"):

        text = str(text).encode("utf-8")
        algorithm = str(algorithm).lower()
        if algorithm not in hashlib.algorithms_guaranteed or algorithm.startswith("shake_"):
            return None, "Unsupported hash algorithm: " + algorithm
        return hashlib.new(algorithm, text).hexdigest()

    def extract_iocs(self, text):
        from laitoxx.features.utilities.ioc_extractor import extract_entities

        entities = extract_entities(_lua_str(text))
        return _python_to_lua(self._lua, [{"kind": entity.kind, "value": entity.value} for entity in entities])

    def base64_encode(self, text):
        return base64.b64encode(str(text).encode("utf-8")).decode("ascii")

    def base64_decode(self, text):
        try:
            return base64.b64decode(str(text)).decode("utf-8")
        except Exception as e:
            return None, str(e)

    def url_encode(self, text):
        return urllib.parse.quote(str(text), safe="")

    def url_decode(self, text):
        return urllib.parse.unquote(str(text))

    def sleep(self, seconds):

        self._budget.check()
        delay = max(0.0, min(float(seconds), 60.0, self._budget.remaining()))
        cancel = self._budget.cancel_event
        if cancel is not None:
            cancel.wait(delay)
        else:
            time.sleep(delay)
        self._budget.check()

    def get_tool_version(self):
        return __version__

    def get_platform(self):
        import platform

        return platform.system()

    def cache_get(self, key):
        return self._cache.get(str(key))

    def cache_set(self, key, value):
        key = str(key)
        if key not in self._cache and len(self._cache) >= self._budget.limits.cache_entries:
            return None, "Plugin cache entry limit reached"
        self._cache[key] = value
        return True

    def cache_clear(self):
        self._cache.clear()
