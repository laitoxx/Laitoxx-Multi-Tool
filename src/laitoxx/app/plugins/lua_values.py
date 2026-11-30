MAX_DEPTH = 64
MAX_ITEMS = 200_000


class LuaValueLimitError(ValueError):
    pass


def _lua_str(value) -> str:

    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _lua_table_to_dict(tbl) -> dict:

    if tbl is None:
        return {}
    result = {}
    try:
        for index, (k, v) in enumerate(tbl.items()):
            if index >= MAX_ITEMS:
                break
            result[_lua_str(k)] = _lua_str(v) if isinstance(v, bytes) else v
    except Exception:
        pass
    return result


def _lua_table_to_python(obj, depth=0, counter=None):

    if obj is None:
        return None
    if hasattr(obj, "items"):
        # I bound depth and item count because Lua tables can be cyclic or arbitrarily large.
        if depth >= MAX_DEPTH:
            raise LuaValueLimitError("Lua value is nested too deeply or contains a cycle")
        counter = counter if counter is not None else [0]
        d = {}
        is_array = True
        max_idx = 0
        for k, v in obj.items():
            counter[0] += 1
            if counter[0] > MAX_ITEMS:
                raise LuaValueLimitError("Lua value contains too many items")
            d[k] = _lua_table_to_python(v, depth + 1, counter)
            if isinstance(k, (int, float)) and int(k) == k and int(k) >= 1:
                max_idx = max(max_idx, int(k))
            else:
                is_array = False
        if is_array and max_idx == len(d) and max_idx > 0:
            return [d[i] for i in range(1, max_idx + 1)]
        return {_lua_str(k): v for k, v in d.items()}
    if isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    return obj


def _python_to_lua(lua, obj, depth=0, counter=None):

    if isinstance(obj, (dict, list, tuple)):
        if depth >= MAX_DEPTH:
            raise LuaValueLimitError("Value is nested too deeply for a plugin")
        counter = counter if counter is not None else [0]
        counter[0] += len(obj)
        if counter[0] > MAX_ITEMS:
            raise LuaValueLimitError("Value contains too many items for a plugin")
    if isinstance(obj, dict):
        tbl = lua.table()
        for k, v in obj.items():
            tbl[k] = _python_to_lua(lua, v, depth + 1, counter)
        return tbl
    if isinstance(obj, (list, tuple)):
        tbl = lua.table()
        for i, v in enumerate(obj, 1):
            tbl[i] = _python_to_lua(lua, v, depth + 1, counter)
        return tbl
    return obj
