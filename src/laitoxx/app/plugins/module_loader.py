import re
from pathlib import Path

from .packages import inside
from .sdk import MODULES


class ModuleLoader:
    def __init__(self, lua, env, root):
        self.lua, self.env, self.root = lua, env, Path(root)
        self.cache, self.loading = {}, set()
        self.bytes = 0
        self.load = lua.eval('function(source, name, env) local fn, err = load(source, name, "t", env); if not fn then error(err) end; return fn() end')
        env["require"] = lua.eval("function(reader) return function(name) return reader(name) end end")(self.require)

    def read(self, path):
        path = inside(self.root, path)
        if path.stat().st_size > 2_000_000:
            raise ValueError("Lua module exceeds 2 MB")
        source = path.read_text(encoding="utf-8")
        self.bytes += len(source.encode("utf-8"))
        if self.bytes > 8_000_000:
            raise ValueError("Plugin module sources exceed 8 MB")
        return source

    def execute(self, path):
        return self.load(self.read(path), "@" + str(path), self.env)

    def require(self, name):
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*", name):
            raise ValueError("Module names use identifiers separated by dots")
        if name in self.cache:
            return self.cache[name]
        if name in self.loading:
            raise ValueError("Circular plugin module dependency: " + name)
        if len(self.cache) + len(self.loading) >= 128:
            raise ValueError("Plugin module limit exceeded")
        self.loading.add(name)
        try:
            if name in MODULES:
                value = self.load(MODULES[name], "=" + name, self.env)
            else:
                relative = Path(*name.split("."))
                path = inside(self.root, relative.with_suffix(".lua"))
                if not path.is_file():
                    path = inside(self.root, relative / "init.lua")
                value = self.execute(path)
            self.cache[name] = True if value is None else value
            return self.cache[name]
        finally:
            self.loading.remove(name)
