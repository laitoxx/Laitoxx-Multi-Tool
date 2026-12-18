from __future__ import annotations

import pytest

lupa = pytest.importorskip("lupa")

from laitoxx.app.plugins import lua_values
from laitoxx.app.plugins.lua_values import (
    LuaValueLimitError,
    _lua_str,
    _lua_table_to_dict,
    _lua_table_to_python,
    _python_to_lua,
)


@pytest.fixture
def lua():
    return lupa.LuaRuntime(unpack_returned_tuples=True)


def test_nested_values_round_trip(lua):
    value = {"name": "probe", "items": [1, 2, {"deep": "yes"}], "flag": True}
    assert _lua_table_to_python(_python_to_lua(lua, value)) == value


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("{10, 20, 30}", [10, 20, 30]),
        ("{[1] = 'a', [3] = 'c'}", {"1": "a", "3": "c"}),
        ("{1, key = 2}", {"1": 1, "key": 2}),
        ("{}", {}),
    ],
)
def test_arrays_are_detected_only_for_dense_sequences(lua, source, expected):
    assert _lua_table_to_python(lua.eval(source)) == expected


def test_cyclic_tables_are_rejected(lua):
    cyclic = lua.eval("(function() local t = {} t.self = t return t end)()")
    with pytest.raises(LuaValueLimitError):
        _lua_table_to_python(cyclic)


def test_item_limit_applies_in_both_directions(lua, monkeypatch):
    monkeypatch.setattr(lua_values, "MAX_ITEMS", 3)
    with pytest.raises(LuaValueLimitError):
        _lua_table_to_python(lua.eval("{1, 2, 3, 4, 5}"))
    with pytest.raises(LuaValueLimitError):
        _python_to_lua(lua, [1, 2, 3, 4, 5])


def test_depth_limit_for_python_values(lua):
    value: list = []
    for _ in range(lua_values.MAX_DEPTH + 1):
        value = [value]
    with pytest.raises(LuaValueLimitError):
        _python_to_lua(lua, value)


def test_scalar_helpers():
    assert _lua_str(None) == ""
    assert _lua_str(b"caf\xc3\xa9") == "caf\u00e9"
    assert _lua_str(b"\xff") == "\ufffd"
    assert _lua_str(42) == "42"
    assert _lua_table_to_dict(None) == {}
    assert _lua_table_to_python(b"raw") == "raw"
