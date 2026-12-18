from __future__ import annotations

import json
import platform

import pytest

pytest.importorskip("lupa")

from laitoxx.app.plugins.engine import run_lua_plugin
from laitoxx.app.plugins.limits import PluginLimits
from laitoxx.app.plugins.packages import read_manifest

LIMITS = PluginLimits(wall_seconds=10, memory_bytes=32_000_000)


@pytest.fixture
def plugin(tmp_path):
    def build(files, **manifest):
        root = tmp_path / "probe"
        root.mkdir(exist_ok=True)
        (root / "plugin.json").write_text(json.dumps({"id": "probe", **manifest}), encoding="utf-8")
        for name, source in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        return read_manifest(root / "plugin.json")

    return build


def run(meta, query="q", options=None, function="search"):
    output: list[str] = []
    result = run_lua_plugin(meta, function, query, options, output_callback=output.append, limits=LIMITS)
    return result, "\n".join(output)


def test_function_entry_receives_query(plugin):
    result, _ = run(plugin({"main.lua": 'return function(q) return "hi " .. q end'}), "there")
    assert result == "hi there"


def test_hook_table_entry(plugin):
    meta = plugin({"main.lua": "return {process = function(q) return q:upper() end}"})
    assert run(meta, "abc", function="process")[0] == "ABC"


def test_table_results_are_serialized_as_json(plugin):
    result, _ = run(plugin({"main.lua": 'return function() return {a = 1, list = {"x", "y"}} end'}))
    assert json.loads(result) == {"a": 1, "list": ["x", "y"]}


def test_options_are_passed_as_a_table(plugin):
    meta = plugin({"main.lua": "return function(q, o) return o.mode .. ':' .. #o.items end"})
    assert run(meta, options={"mode": "fast", "items": [1, 2, 3]})[0] == "fast:3"


def test_missing_hook_is_reported(plugin):
    result, output = run(plugin({"main.lua": "return {process = function() end}"}))
    assert result is None
    assert "does not define function 'search'" in output


def test_nil_error_tuple_is_reported(plugin):
    result, output = run(plugin({"main.lua": 'return function() return nil, "provider failed" end'}))
    assert result is None
    assert "provider failed" in output


def test_modules_resolve_files_and_packages(plugin):
    meta = plugin({
        "main.lua": 'local a = require("lib.a") local p = require("pkg") '
                    'return function() return a.name .. "+" .. p.name .. ":" .. tostring(require("lib.a") == a) end',
        "lib/a.lua": 'return {name = "a"}',
        "pkg/init.lua": 'return {name = "pkg"}',
    })
    assert run(meta)[0] == "a+pkg:true"


def test_circular_modules_are_reported(plugin):
    meta = plugin({
        "main.lua": 'require("lib.a") return function() return "unreachable" end',
        "lib/a.lua": 'return require("lib.b")',
        "lib/b.lua": 'return require("lib.a")',
    })
    result, output = run(meta)
    assert result is None
    assert "Circular" in output


@pytest.mark.parametrize("name", ["../escape", "lib/a", "1abc", ""])
def test_invalid_module_names_are_rejected(plugin, name):
    meta = plugin({"main.lua": f'require("{name}") return function() return "loaded" end'})
    result, output = run(meta)
    assert result is None
    assert "Module names" in output


def test_sdk_modules(plugin):
    meta = plugin({
        "main.lua": 'local ltx = require("ltx") '
                    'return function() return ltx.json.encode({1, 2}) .. "|" .. ltx.config("missing", "fallback") end',
    })
    encoded, fallback = run(meta)[0].split("|")
    assert json.loads(encoded) == [1, 2]
    assert fallback == "fallback"


def test_private_host_attributes_are_hidden(plugin):
    meta = plugin({"main.lua": "return function() return tostring(pcall(function() return host._budget end)) end"})
    assert run(meta)[0] == "false"


def test_unsupported_platform_is_refused(plugin):
    current = {"Darwin": "macOS"}.get(platform.system(), platform.system())
    other = next(name for name in ("Windows", "Linux", "macOS") if name != current)
    result, output = run(plugin({"main.lua": "return function() return 1 end"}, supported_os=[other]))
    assert result is None
    assert "Unsupported operating system" in output
