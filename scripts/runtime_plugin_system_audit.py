import contextlib
import io
import json
import logging
import tempfile
from pathlib import Path
from unittest.mock import patch

from lupa import LuaRuntime

from laitoxx.app.plugins.discovery import _load_plugin_meta, apply_settings_to_plugins, discover_lua_plugins
from laitoxx.app.plugins.engine import HostAPI, run_lua_plugin
from laitoxx.app.plugins.packages import create_project, inside
from laitoxx.core.settings.network_manager import NetworkManager
from laitoxx.interfaces.gui.plugin_syntax_check import check_lua_syntax


def execute(meta, source, query="demo"):
    Path(meta.filepath).write_text(source)
    output = []
    result = run_lua_plugin(meta, "search", query, output_callback=output.append)
    return result, output


def main():
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        meta = create_project(root / "example", {"id": "example", "config_schema": [{"key": "language", "default": "en"}]})
        assert _load_plugin_meta(meta.manifest_path).id == "example"
        assert [item.id for item in discover_lua_plugins(root)] == ["example"]
        apply_settings_to_plugins([meta], {"example": {"config": {"other": 2}}})
        assert meta.config_values == {"language": "en", "other": 2}
        assert json.loads(run_lua_plugin(meta, "search", " test "))["query"] == "test"
        source = 'local a=require("lib.normalize"); local b=require("lib.normalize"); return function(q) return {same=a==b,value=a.trim(q)} end'
        result, _ = execute(meta, source, " hello ")
        assert json.loads(result) == {"same": True, "value": "hello"}
        (Path(meta.root_path) / "lib/cycle.lua").write_text('return require("lib.cycle")')
        result, output = execute(meta, 'return require("lib.cycle")')
        assert result is None and "Circular" in " ".join(output)
        for source in ('return require("../outside")', 'return host._session', 'return host.__class__', 'return require("os")'):
            result, output = execute(meta, source)
            assert result is None and output
        outside = root / "example-sibling"
        outside.mkdir()
        (outside / "secret.txt").write_text("private")
        paths = ["../example-sibling/secret.txt"]
        try:
            (Path(meta.root_path) / "escape").symlink_to(outside, target_is_directory=True)
            paths.append("escape/secret.txt")
        except OSError:
            pass
        for path in paths:
            with contextlib.suppress(ValueError):
                inside(meta.root_path, path)
                raise AssertionError("Plugin path escaped root")
        result, output = execute(meta, 'return function() return nil, "provider unavailable" end')
        assert result is None and "provider unavailable" in " ".join(output)
        assert not check_lua_syntax('local text = "-- this is a string"\nreturn function() if true then return text end end')
        assert check_lua_syntax('return function(')
        fixture = 'return {id="legacy", name="Legacy", search=function(q) return q end}'
        (root / "legacy.lua").write_text(fixture)
        legacy = _load_plugin_meta(str(root / "legacy.lua"))
        assert run_lua_plugin(legacy, "search", "compatible") == "compatible"
        (root / "loop.lua").write_text('while true do end')
        assert _load_plugin_meta(str(root / "loop.lua")) is None
        captured = []
        lua = LuaRuntime(unpack_returned_tuples=True)
        host = HostAPI(meta, lua)

        class Response:
            status_code, encoding, headers, url = 200, "utf-8", {}, "https://example.org/"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def iter_content(self, _size):
                yield b'{"name":"demo"}'

        def request(method, url, **kwargs):
            captured.append((method, url, kwargs))
            return Response()

        with patch.object(host._session, "request", request):
            payload = host.http_request("GET", "https://example.org/", lua.table_from({"timeout": 500}))
            assert payload["ok"] and captured[-1][2]["timeout"] == 60
            assert host.http_get("https://example.org/") == '{"name":"demo"}'
        assert host._session.network_scope == "plugin"
        host._session.close()
        with contextlib.redirect_stdout(io.StringIO()):
            NetworkManager.apply({"enabled": False})
    print("PASS manifests, modules, cache, cycles, SDK HTTP, defaults, legacy plugins, errors and path/Python boundaries")


if __name__ == "__main__":
    main()
