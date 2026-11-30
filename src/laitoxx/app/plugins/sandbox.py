from __future__ import annotations

from typing import TYPE_CHECKING

from .limits import PluginLimits

if TYPE_CHECKING:
    from lupa import LuaRuntime

    from .engine import HostAPI

# I copy libraries, drop string.dump and lock the string metatable so plugins never reach runtime originals or bytecode.
_BASE_ENV = """
function(subject_limit, pattern_limit, stopped)
    local function copy(source, drop)
        local result = {}
        if type(source) ~= "table" then return result end
        for key, value in pairs(source) do
            if not (drop and drop[key]) then result[key] = value end
        end
        return result
    end

    local safe_string = copy(string, {dump = true})
    local raw = {find = string.find, match = string.match, gmatch = string.gmatch, gsub = string.gsub, rep = string.rep}

    local function guard(subject, pattern, plain)
        if type(subject) == "string" and #subject > subject_limit then
            error("sandbox: string is too long for pattern matching", 3)
        end
        if not plain and type(pattern) == "string" and #pattern > pattern_limit then
            error("sandbox: pattern is too long", 3)
        end
    end

    safe_string.find = function(s, p, init, plain) guard(s, p, plain) return raw.find(s, p, init, plain) end
    safe_string.match = function(s, p, init) guard(s, p) return raw.match(s, p, init) end
    safe_string.gmatch = function(s, p, init) guard(s, p) return raw.gmatch(s, p, init) end
    safe_string.gsub = function(s, p, r, n) guard(s, p) return raw.gsub(s, p, r, n) end
    safe_string.rep = function(s, n, sep)
        local size = (#tostring(s) + #tostring(sep or "")) * math.max(0, tonumber(n) or 0)
        if size > subject_limit then error("sandbox: string.rep result is too large", 2) end
        return raw.rep(s, n, sep)
    end

    local string_meta = getmetatable("")
    string_meta.__index = safe_string
    string_meta.__metatable = false

    local raw_setmetatable = setmetatable
    local function safe_setmetatable(target, meta)
        if type(meta) == "table" and rawget(meta, "__gc") ~= nil then
            error("sandbox: __gc finalizers are not available to plugins", 2)
        end
        return raw_setmetatable(target, meta)
    end

    -- I rethrow once the run is stopped so a plugin cannot swallow the stop inside pcall.
    local raw_pcall, raw_xpcall, pack, unpack_values = pcall, xpcall, table.pack, table.unpack
    local function settle(results)
        if not results[1] then
            local reason = stopped()
            if reason ~= "" then error(reason, 0) end
        end
        return unpack_values(results, 1, results.n)
    end
    local function safe_pcall(fn, ...) return settle(pack(raw_pcall(fn, ...))) end
    local function safe_xpcall(fn, handler, ...) return settle(pack(raw_xpcall(fn, handler, ...))) end

    local env = {
        type = type, tostring = tostring, tonumber = tonumber,
        pairs = pairs, ipairs = ipairs, next = next, select = select,
        unpack = table.unpack or unpack,
        pcall = safe_pcall, xpcall = safe_xpcall, error = error, assert = assert,
        rawget = rawget, rawset = rawset, rawequal = rawequal, rawlen = rawlen,
        setmetatable = safe_setmetatable, getmetatable = getmetatable,
        string = safe_string, table = copy(table), math = copy(math), utf8 = copy(utf8),
    }
    env._G = env
    return env
end
"""

_HOOK = """
function(tick, step)
    debug.sethook(function()
        local reason = tick(step)
        if reason ~= "" then error(reason, 0) end
    end, "", step)
end
"""


def create_base_env(lua: LuaRuntime, limits: PluginLimits | None = None, stopped=None):
    limits = limits or PluginLimits()
    return lua.eval(_BASE_ENV)(limits.pattern_subject, limits.pattern_length, stopped or (lambda: ""))


def install_instruction_hook(lua: LuaRuntime, tick, step: int = 100_000) -> None:
    lua.eval(_HOOK)(tick, step)


def remove_instruction_hook(lua: LuaRuntime) -> None:
    lua.execute("debug.sethook()")


def _create_sandbox_env(lua: LuaRuntime, host: HostAPI, limits: PluginLimits | None = None):
    env = create_base_env(lua, limits, host._budget.reason)
    env["host"] = host
    env["print"] = lua.eval("function(host_obj) return function(...) host_obj:print(...) end end")(host)
    return env
