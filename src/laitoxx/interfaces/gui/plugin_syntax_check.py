import re


def check_lua_syntax(source: str) -> list[dict]:
    try:
        from lupa import LuaRuntime
        lua = LuaRuntime(register_eval=False, register_builtins=False)
        lua.compile(source, name="plugin")
    except ImportError:
        return [{"line": 1, "message": "Install lupa to validate Lua syntax", "severity": "error"}]
    except Exception as error:
        match = re.search(r":(\d+):", str(error))
        return [{"line": int(match[1]) if match else 1, "message": str(error), "severity": "error"}]
    return []
