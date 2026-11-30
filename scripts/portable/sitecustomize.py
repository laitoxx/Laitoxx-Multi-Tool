from __future__ import annotations

import os
import sys
from pathlib import Path

RUNTIME = Path(sys.executable).resolve().parent
ROOT = RUNTIME.parent
APP = ROOT / "app"
DATA = ROOT / "data"
QT = RUNTIME / "Lib" / "site-packages" / "PyQt6" / "Qt6"

# I initialize child interpreters too, including the crypto backend and plugin subprocesses.
os.environ["LAITOXX_PORTABLE"] = "1"
os.environ["LAITOXX_DATA_DIR"] = str(DATA)
os.environ["APPDATA"] = str(DATA / "appdata" / "Roaming")
os.environ["LOCALAPPDATA"] = str(DATA / "appdata" / "Local")
os.environ["USERPROFILE"] = str(DATA / "profile")
os.environ["TEMP"] = str(DATA / "temp")
os.environ["TMP"] = str(DATA / "temp")
for _key in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "TEMP"):
    Path(os.environ[_key]).mkdir(parents=True, exist_ok=True)
os.environ["XDG_CONFIG_HOME"] = str(DATA / "config")
os.environ["XDG_CACHE_HOME"] = str(DATA / "cache")
os.environ["PYTHONNOUSERSITE"] = "1"
os.environ["QT_PLUGIN_PATH"] = str(QT / "plugins")
os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(QT / "plugins" / "platforms")
os.environ["QTWEBENGINEPROCESS_PATH"] = str(QT / "bin" / "QtWebEngineProcess.exe")
os.environ["QTWEBENGINE_RESOURCES_PATH"] = str(QT / "resources")
os.environ["QTWEBENGINE_LOCALES_PATH"] = str(QT / "translations" / "qtwebengine_locales")
os.environ["TCL_LIBRARY"] = str(RUNTIME / "tcl" / "tcl8.6")
os.environ["TK_LIBRARY"] = str(RUNTIME / "tcl" / "tk8.6")
os.environ["MAGIC"] = str(RUNTIME / "native" / "magic.mgc")
os.environ["LAITOXX_NUCLEI_TEMPLATES"] = str(APP / "resources" / "nuclei-templates")
os.environ["TESSDATA_PREFIX"] = str(APP / "resources" / "tessdata")
_directories = [RUNTIME, RUNTIME / "tools", RUNTIME / "native", QT / "bin", RUNTIME / "DLLs"]
os.environ["PATH"] = os.pathsep.join(map(str, _directories)) + os.pathsep + os.environ.get("PATH", "")
_dll_handles = [os.add_dll_directory(str(path)) for path in _directories if path.is_dir()]
sys.dont_write_bytecode = True
