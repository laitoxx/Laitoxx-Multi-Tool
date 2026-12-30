from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path


def run(root: Path) -> int:
    started = time.monotonic()
    report = {"root": str(root), "python": sys.version, "checks": [], "failures": []}
    output = root / "data" / "portable-check.json"

    def save():
        report["elapsed_seconds"] = round(time.monotonic() - started, 2)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    def check(name, action):
        try:
            detail = action()
            report["checks"].append({"name": name, "detail": str(detail or "OK")})
        except Exception:
            report["failures"].append({"name": name, "traceback": traceback.format_exc()})
        if not name.startswith("import ") or len(report["checks"]) % 25 == 0 or report["failures"]:
            save()

    def isolation():
        import ctypes

        assert sys.flags.isolated and sys.flags.ignore_environment
        assert ctypes.windll.kernel32.GetACP() == 65001
        assert Path(sys.prefix).is_relative_to(root)
        assert all(Path(path).resolve().is_relative_to(root) for path in sys.path)
        from laitoxx.core.settings.paths import DATA_DIR, PROJECT_ROOT

        assert DATA_DIR == root / "data"
        assert PROJECT_ROOT == root / "app"
        return sys.path

    check("isolated interpreter and portable paths", isolation)
    # I render the hidden diagnostic page in software so the check does not depend on the desktop GPU session.
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "") + " --disable-gpu"
    from PyQt6.QtWidgets import QApplication

    import laitoxx.app.bootstrap  # noqa: F401

    application = QApplication(["portable-check"])
    for path in sorted((root / "app" / "src" / "laitoxx").rglob("*.py")):
        relative = path.relative_to(root / "app" / "src").with_suffix("")
        if relative.name == "__main__":
            continue
        module = ".".join(relative.parts)
        check("import " + module, lambda name=module: importlib.import_module(name))

    def catalog():
        from laitoxx.app.tool_registry import TOOL_REGISTRY

        for spec in TOOL_REGISTRY.values():
            assert callable(spec.func)
        return f"{len(TOOL_REGISTRY)} resolved tool handlers"

    check("dynamic tool catalog", catalog)

    def themes():
        from laitoxx.core.settings.paths import BUNDLED_THEMES_DIR
        from laitoxx.core.settings.theme import list_themes, load_default_theme, load_theme, normalize_theme

        bundled = sorted(BUNDLED_THEMES_DIR.glob("*.json"))
        assert len(bundled) >= 10, bundled
        listed = list_themes()
        assert len(listed) >= len(bundled), listed
        for _name, path in listed:
            data = load_theme(path)
            assert data, path
            normalize_theme(data)
        assert load_default_theme()
        return f"{len(listed)} themes load"

    check("bundled themes", themes)

    def translations():
        catalogs = root / "app" / "src" / "laitoxx" / "core" / "translations"
        sizes = {lang: len(json.loads((catalogs / f"{lang}.json").read_text(encoding="utf-8")))
                 for lang in ("en", "ru", "uk", "tr")}
        assert len(set(sizes.values())) == 1 and min(sizes.values()) > 1000, sizes
        return sizes

    check("interface translations", translations)

    def lua_plugins():
        from laitoxx.app.plugins.discovery import discover_lua_plugins
        from laitoxx.app.plugins.engine import run_lua_plugin

        plugins = {plugin.id: plugin for plugin in discover_lua_plugins()}
        expected = {"ioc_extractor", "ip_lookup", "github_chronolocation", "leakosint_search"}
        assert expected <= set(plugins), sorted(plugins)
        output = []
        result = run_lua_plugin(plugins["ioc_extractor"], "search", "mail admin@example.org about 8.8.8.8",
                                output_callback=output.append)
        assert result and "admin@example.org" in result, (result, output)
        return f"{len(plugins)} plugins found, sandbox run OK"

    check("Lua plugins discover and run", lua_plugins)

    def writable_data():
        from laitoxx.core.settings.paths import DATA_DIR, ensure_runtime_dirs

        ensure_runtime_dirs()
        probe = DATA_DIR / "settings" / "portable-write-probe.txt"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return str(DATA_DIR)

    check("writable data folder", writable_data)
    for name in ("ssl", "sqlite3", "ctypes", "lzma", "bz2", "tkinter", "cryptography.hazmat.primitives.ciphers",
                 "Cryptodome.Cipher.AES", "cv2", "pyexiv2", "kreuzberg", "magic", "binwalk", "google.protobuf"):
        check("native import " + name, lambda name=name: importlib.import_module(name))

    def fixtures():
        import binwalk
        import duckdb
        import magic
        import numpy as np
        from lupa import LuaRuntime
        from PIL import Image

        path = root / "data" / "probe.png"
        Image.new("RGB", (32, 32), "red").save(path)
        assert magic.from_file(str(path), mime=True) == "image/png"
        findings = binwalk.scan(str(path), signature=True, quiet=True)
        assert any("PNG" in item.description for module in findings for item in module.results)
        assert duckdb.sql("select 6 * 7").fetchone() == (42,)
        assert int(np.dot([2, 3], [4, 5])) == 23
        assert LuaRuntime().eval("6*7") == 42
        path.unlink()
        return "PNG, libmagic, Binwalk signature, DuckDB, NumPy, Lua"

    check("native functionality", fixtures)

    def ocr():
        from PIL import Image, ImageDraw, ImageFont

        from laitoxx.features.utilities.photo_intel.ocr import installed_languages, read_text

        assert {"eng", "rus", "ukr", "tur", "chi_tra", "chi_sim", "jpn", "kor"} <= installed_languages()
        picture = Image.new("RGB", (500, 100), "white")
        ImageDraw.Draw(picture).text((15, 15), "PORTABLE 12345", fill="black", font=ImageFont.load_default(size=40))
        text = read_text(picture, ["eng"])
        assert "PORTABLE" in text, text
        return text

    check("offline OCR", ocr)

    def child_python():
        result = subprocess.run([sys.executable, "-I", "-c",
                                 "from cryptography.exceptions import InvalidSignature; import laitoxx; print('OK')"],
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "OK"

    check("child Python crypto backend", child_python)
    for name, flag in (("grammpars", "--version"), ("nuclei", "-version"), ("httpx", "-version"), ("naabu", "-version"), ("masscan", "--selftest")):
        def probe(name=name, flag=flag):
            command = [str(root / "runtime" / "tools" / (name + ".exe")), flag]
            if name not in {"masscan", "grammpars"}:
                command.append("-duc")
            process = subprocess.run(command,
                                     capture_output=True, text=True, errors="replace", timeout=60,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            assert process.returncode == 0, process.stderr
            return (process.stdout + process.stderr).strip()[-500:]

        check("external " + name, probe)

    def cognipass():
        work = root / "data" / "cognipass-probe"
        work.mkdir(exist_ok=True)
        answer = "\n".join(("Alice", "", "", "", "", "", "n", "n", "n", "8", "8", "1", "probe.txt", ""))
        process = subprocess.run([str(root / "runtime" / "tools" / "cognipass.exe"), "--interactive"],
                                 cwd=work, input=answer, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
        assert process.returncode == 0, process.stderr
        assert (work / "probe.txt").stat().st_size > 0
        (work / "probe.txt").unlink()
        work.rmdir()

    check("CogniPass generates a local fixture", cognipass)

    def window():
        from PyQt6.QtCore import Qt

        from laitoxx.interfaces.gui.main_window import MainWindow

        widget = MainWindow()
        widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        widget.show()
        application.processEvents()
        assert widget.isVisible()
        widget.grab().save(str(root / "data" / "portable-main-window.png"))
        widget.close()
        application.processEvents()

    check("main window opens and closes", window)

    def windowless_startup():
        marker = root / "data" / "windowless-startup.txt"
        marker.unlink(missing_ok=True)
        code = """
import sys
from pathlib import Path
from unittest.mock import patch
from laitoxx.app.bootstrap import StartupController
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QApplication
marker = Path(sys.argv[1])
sys.stdout = sys.stderr = marker.with_suffix('.log').open('w', encoding='utf-8')
app = QApplication(['portable-startup-check'])
controller = StartupController(app)
controller.splash.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
def ready():
    controller.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    controller.window.show()
    marker.write_text('bootstrap-ready', encoding='utf-8')
    controller.window.close()
    controller.splash.close()
    app.quit()
controller.reveal = ready
with patch('laitoxx.core.settings.tos.is_accepted', return_value=True):
    controller.start()
    QTimer.singleShot(45000, app.quit)
    app.exec()
raise SystemExit(0 if marker.exists() else 1)
"""
        process = subprocess.run([str(root / "runtime" / "pythonw.exe"), "-I", "-X", "utf8", "-c", code, str(marker)],
                                 timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        assert process.returncode == 0
        assert marker.read_text(encoding="utf-8") == "bootstrap-ready"
        marker.unlink()

    check("windowless Python bootstrap", windowless_startup)

    def webengine():
        from PyQt6.QtCore import QEventLoop, QTimer
        from PyQt6.QtWebEngineWidgets import QWebEngineView

        view = QWebEngineView()
        loop = QEventLoop()
        loaded = []
        view.loadFinished.connect(lambda success: (loaded.append(success), loop.quit()))
        view.setHtml("<html><body>Portable WebEngine</body></html>")
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(20000)
        loop.exec()
        timer.stop()
        assert loaded == [True], loaded
        view.close()
        view.deleteLater()
        application.processEvents()

    check("Qt WebEngine local page", webengine)
    report["passed"] = not report["failures"]
    save()
    return 0 if report["passed"] else 1
