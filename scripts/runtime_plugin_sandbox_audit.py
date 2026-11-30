import contextlib
import json
import logging
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

from laitoxx.app.plugins.engine import run_lua_plugin
from laitoxx.app.plugins.limits import PluginLimits, PluginPermissions
from laitoxx.app.plugins.net_guard import PluginNetworkDenied, check_destination
from laitoxx.app.plugins.packages import create_project, read_manifest, validate_manifest

FAST = PluginLimits(wall_seconds=2, memory_bytes=16_000_000, output_bytes=20_000)


def run(meta, source, limits=FAST, **kwargs):
    Path(meta.filepath).write_text(source, encoding="utf-8")
    output = []
    started = time.monotonic()
    result = run_lua_plugin(meta, "search", "q", output_callback=output.append, limits=limits, **kwargs)
    return result, " ".join(output), time.monotonic() - started


def expect_stop(meta, source, words, limits=FAST, **kwargs):
    result, output, elapsed = run(meta, source, limits, **kwargs)
    assert result is None, (source, result)
    assert any(word in output for word in words), (source, output)
    assert elapsed < 15, (source, elapsed)


def check_cpu_and_memory(meta):
    expect_stop(meta, "while true do end", ["time limit"])
    expect_stop(meta, "return function() while true do pcall(function() while true do end end) end end", ["time limit"])
    expect_stop(meta, "return function() local t = {} while true do t[#t + 1] = {1, 2, 3, 4} end end", ["memory", "time limit"])
    cancel = threading.Event()
    threading.Timer(0.3, cancel.set).start()
    expect_stop(meta, "return function() while true do end end", ["cancelled"], PluginLimits(wall_seconds=30), cancel_event=cancel)
    cancel = threading.Event()
    threading.Timer(0.3, cancel.set).start()
    expect_stop(meta, "return function() host:sleep(30) return 'late' end", ["cancelled"], PluginLimits(wall_seconds=30), cancel_event=cancel)


def check_environment(meta):
    probe = """return function()
        return {
            dump = tostring(string.dump), method_dump = tostring(("").dump),
            meta = tostring(getmetatable("")), load = tostring(load), debug = tostring(debug),
            os = tostring(os), io = tostring(io), coll = tostring(collectgarbage), py = tostring(python),
            upper = ("abc"):upper(),
        }
    end"""
    result, output, _ = run(meta, probe)
    data = json.loads(result)
    assert data["upper"] == "ABC", data
    assert all(data[key] == "nil" for key in ("dump", "method_dump", "load", "debug", "os", "io", "coll", "py")), data
    assert data["meta"] == "false", data
    for source in ('return function() return string.rep("x", 100000000) end',
                   'return function() return setmetatable({}, {__gc = function() end}) end',
                   'return function() return string.find(("a"):rep(10), ("a?"):rep(600)) end'):
        expect_stop(meta, source, ["sandbox"])
    expect_stop(meta, 'return function() local t = {} t.self = t return t end', ["nested too deeply", "cycle"])
    result, output, _ = run(meta, 'return function() for i = 1, 100000 do print(("x"):rep(100)) end return "done" end')
    assert result == "done" and "output limit" in output


def check_files(root):
    meta = create_project(root / "files", {"id": "files"})
    for target in ("main.lua", "plugin.json", "lib/evil.lua", "run.bat"):
        result, output, _ = run(meta, f'return function() local ok, err = host:write_file("{target}", "x") return tostring(ok) .. ":" .. tostring(err) end')
        assert result.startswith("nil:"), (target, result)
    result, _, _ = run(meta, 'return function() return tostring(host:write_file("data/out.txt", "hello")) end')
    assert result == "true" and (Path(meta.root_path) / "data/out.txt").read_text() == "hello"
    limited = PluginLimits(wall_seconds=5, file_write_bytes=1000, total_write_bytes=1500)
    result, _, _ = run(meta, 'return function() return tostring(host:write_file("big.txt", ("x"):rep(2000))) end', limited)
    assert result == "nil", result
    result, _, _ = run(meta, 'return function() host:write_file("a.txt", ("x"):rep(900)) return tostring(host:write_file("b.txt", ("x"):rep(900))) end', limited)
    assert result == "nil", result
    manifest = Path(meta.manifest_path)
    data = json.loads(manifest.read_text())
    data["permissions"] = {"filesystem": "none", "network": False}
    manifest.write_text(json.dumps(data))
    meta = read_manifest(manifest)
    result, _, _ = run(meta, 'return function() local ok, err = host:read_file("main.lua") return tostring(ok) .. ":" .. err end')
    assert result.startswith("nil:") and "does not permit" in result, result
    result, _, _ = run(meta, 'return function() local r = host:http_request("GET", "https://example.org/") return r.error end')
    assert "does not permit" in result, result


def check_network():
    default = PluginPermissions()
    blocked = ["http://127.0.0.1/", "http://localhost:8080/", "http://[::1]/", "http://169.254.169.254/latest/meta-data",
               "http://10.0.0.1/", "http://192.168.1.1/", "http://[::ffff:127.0.0.1]/", "http://metadata.google.internal/",
               "http://router/", "file:///etc/passwd", "ftp://example.org/", "http://user:pw@example.org/", "http://0.0.0.0/"]
    for url in blocked:
        with contextlib.suppress(PluginNetworkDenied):
            check_destination(url, default)
            raise AssertionError("Allowed " + url)
    with patch("laitoxx.app.plugins.net_guard._addresses", return_value=("10.1.2.3",)):
        with contextlib.suppress(PluginNetworkDenied):
            check_destination("https://rebind.example/", default)
            raise AssertionError("Allowed private resolution")
    with patch("laitoxx.app.plugins.net_guard._addresses", return_value=("93.184.215.14",)):
        assert check_destination("https://example.org/", default) == "example.org"
        scoped = PluginPermissions(hosts=("example.org",))
        assert check_destination("https://api.example.org/", scoped)
        with contextlib.suppress(PluginNetworkDenied):
            check_destination("https://example.net/", scoped)
            raise AssertionError("Allowed host outside the allowlist")
    assert check_destination("http://127.0.0.1/", PluginPermissions(local_network=True))
    for value in ({"network": "yes"}, {"filesystem": "all"}, {"shell": True}, {"network": []}, "all"):
        with contextlib.suppress(ValueError):
            validate_manifest({"id": "x", "permissions": value})
            raise AssertionError(f"Accepted permissions {value!r}")


def check_redirects(root):
    meta = create_project(root / "net", {"id": "net"})
    calls = []

    class Response:
        def __init__(self, status, location=None):
            self.status_code, self.encoding, self.url = status, "utf-8", ""
            self.headers = {"Location": location} if location else {}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def iter_content(self, _size):
            yield b"ok"

    def request(_session, method, url, **kwargs):
        calls.append((method, url, kwargs.get("allow_redirects")))
        if url.endswith("/start"):
            return Response(302, "http://127.0.0.1/admin")
        if url.endswith("/loop"):
            return Response(301, "https://93.184.215.14/loop")
        return Response(200)

    with patch("requests.Session.request", request):
        result, _, _ = run(meta, 'return function() return host:http_request("GET", "https://93.184.215.14/start").error end')
        assert "non-public" in result and calls[-1][1].endswith("/start") and calls[-1][2] is False, (result, calls)
        result, _, _ = run(meta, 'return function() return host:http_request("GET", "https://93.184.215.14/loop").error end')
        assert "redirect limit" in result, result
        result, _, _ = run(meta, 'return function() return host:http_request("GET", "https://93.184.215.14/ok").body end')
        assert result == "ok", result
        result, _, _ = run(meta, 'return function() local r = host:http_request("GET", "https://93.184.215.14/ok", {headers = {Host = "internal"}}) return r.error end')
        assert "not allowed" in result, result
        limited = PluginLimits(wall_seconds=5, http_requests=3)
        result, _, _ = run(meta, 'return function() local last for i = 1, 5 do last = host:http_request("GET", "https://93.184.215.14/ok") end return last.error end', limited)
        assert "HTTP requests" in result, result


def main():
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        meta = create_project(root / "sandbox", {"id": "sandbox"})
        check_cpu_and_memory(meta)
        check_environment(meta)
        check_files(root)
        check_network()
        check_redirects(root)
    print("PASS CPU/time/cancel limits, memory, frozen environment, patterns, finalizers, output, file and network policy")


if __name__ == "__main__":
    main()
