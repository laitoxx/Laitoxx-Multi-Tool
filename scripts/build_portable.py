from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from portable.build_support import copy_distributions, copy_tree, dependencies, digest, obtain_assets
from portable.native_host import build_hosts
from portable.vendor import install_assets

ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / "scripts" / "portable"


def build(destination: Path, tools: Path) -> Path:
    if sys.platform != "win32" or struct.calcsize("P") != 8 or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise RuntimeError("Build using 64-bit CPython on Windows")
    if destination.exists():
        raise RuntimeError(f"Destination already exists; select a fresh directory: {destination}")
    distributions = dependencies(ROOT / "requirements.txt")
    assets = obtain_assets(SUPPORT / "assets.lock.json", ROOT / "cache" / "portable-assets")
    destination.mkdir(parents=True)
    app, runtime = destination / "app", destination / "runtime"
    app.mkdir()
    runtime.mkdir()
    for name in ("src", "resources", "bd", "licenses"):
        print(f"Copying {name}", flush=True)
        copy_tree(ROOT / name, app / name)
    # I ship only the maintained example plugins, never a user's installed extensions or credentials.
    plugins = app / "lua_plugins"
    plugins.mkdir()
    for name in ("_template.lua", "github_chrono_locator.lua", "ioc_extractor.lua", "leakosint_api_search.lua"):
        shutil.copy2(ROOT / "lua_plugins" / name, plugins / name)
    copy_tree(ROOT / "lua_plugins" / "ip_lookup", plugins / "ip_lookup")
    for name in ("requirements.txt", "THIRD_PARTY_LICENSES.md", "PLUGINS.md", "NETWORKING.md"):
        shutil.copy2(ROOT / name, app / name)
    for name in ("portable_boot.py", "portable_check.py"):
        shutil.copy2(SUPPORT / name, app / name)
    (app / "scripts").mkdir()
    for source in (ROOT / "scripts").glob("runtime_*audit.py"):
        shutil.copy2(source, app / "scripts" / source.name)
    print("Copying standalone CPython and standard library", flush=True)
    base = Path(sys.base_prefix)
    for name in ("python.exe", "pythonw.exe", "python3.dll", f"python{sys.version_info.major}{sys.version_info.minor}.dll",
                 "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(base / name, runtime / name)
    for name in ("Lib", "DLLs", "tcl"):
        copy_tree(base / name, runtime / name)
    print("Building UTF-8 Windows Python hosts", flush=True)
    build_hosts(runtime)
    packages = runtime / "Lib" / "site-packages"
    packages.mkdir(exist_ok=True)
    print("Copying dependency closure and package data", flush=True)
    inventory = copy_distributions(distributions, packages)
    shutil.copy2(SUPPORT / "sitecustomize.py", runtime / "Lib" / "sitecustomize.py")
    (runtime / f"python{sys.version_info.major}{sys.version_info.minor}._pth").write_text(
        ".\nLib\nDLLs\nLib/site-packages\n../app/src\n../app\nimport site\n", encoding="utf-8")
    print("Installing native libraries, OCR models, templates and Binwalk", flush=True)
    install_assets(assets, destination)
    tool_dir = runtime / "tools"
    tool_dir.mkdir()
    for name in ("naabu.exe", "httpx.exe", "nuclei.exe", "masscan.exe", "cognipass.exe",
                 "cognipass.build.json", "cognipass.LICENSE.txt", "grammpars.exe"):
        source = tools / name
        if not source.is_file():
            raise RuntimeError(f"Required external component is missing: {source}")
        shutil.copy2(source, tool_dir / name)
    if json.loads((tool_dir / "cognipass.build.json").read_text())["cpu"] != "baseline":
        raise RuntimeError("Portable CogniPass must be compiled with --cpu baseline")
    # I copy the redistributable VC runtime already shipped with Qt next to all child executables.
    qt_bin = packages / "PyQt6" / "Qt6" / "bin"
    for dll in qt_bin.glob("*140*.dll"):
        shutil.copy2(dll, runtime / dll.name)
        shutil.copy2(dll, tool_dir / dll.name)
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
    subprocess.run([str(compiler), "/nologo", "/target:winexe", "/platform:x64", "/optimize+",
                    "/reference:System.Windows.Forms.dll", f"/win32icon:{ROOT / 'resources/icons/ico.ico'}",
                    f"/out:{destination / 'Laitoxx.exe'}", str(SUPPORT / "launcher.cs")], check=True)
    shutil.copy2(SUPPORT / "README-portable.txt", destination / "README-portable.txt")
    shutil.copy2(SUPPORT / "assets.lock.json", destination / "assets.lock.json")
    inventory.append({"name": "binwalk", "version": "2.3.4", "source": "upstream tag with documented compatibility patches"})
    manifest = {"created_utc": datetime.now(UTC).isoformat(), "python": sys.version,
                "platform": "Windows x64", "distributions": inventory,
                "external_tools": {p.name: digest(p) for p in tool_dir.glob("*.exe")}}
    manifest["runtime_host"] = {
        "api": "Py_Main through python3.dll", "windows_code_page": "UTF-8", "minimum_windows": "Windows 10 1903 x64",
        "source_sha256": {name: digest(SUPPORT / name) for name in
                          ("python_host.c", "python_host.manifest", "native_host.py", "launcher.cs", "sitecustomize.py")},
        "binaries": {name: digest(runtime / name) for name in
                     ("python.exe", "pythonw.exe", "python3.dll", f"python{sys.version_info.major}{sys.version_info.minor}.dll")},
    }
    manifest["application_source_sha256"] = hashlib.sha256(
        "".join(digest(path) for path in sorted((app / "src").rglob("*.py"))).encode()
    ).hexdigest()
    (destination / "build-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return destination


def archive_bundle(bundle: Path) -> Path:
    report = bundle / "data" / "portable-check.json"
    if not report.is_file() or not json.loads(report.read_text(encoding="utf-8")).get("passed"):
        raise RuntimeError("Run Laitoxx.exe --self-test successfully before archiving")
    target = bundle.with_suffix(".zip")
    if target.exists():
        raise RuntimeError(f"Archive already exists: {target}")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(bundle.rglob("*")):
            relative = path.relative_to(bundle)
            if path.is_file() and relative.parts[0] != "data" and "__pycache__" not in relative.parts:
                archive.write(path, Path(bundle.name) / relative)
    shutil.copy2(report, target.with_suffix(".validation.json"))
    target.with_suffix(".zip.sha256").write_text(f"{digest(target)}  {target.name}\n", encoding="ascii")
    return target


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "Laitoxx-Portable-Windows-x64")
    parser.add_argument("--tools", type=Path, default=ROOT / "cache" / "portable-tools")
    parser.add_argument("--archive-only", action="store_true")
    args = parser.parse_args()
    if args.archive_only:
        print(archive_bundle(args.output.resolve()))
    else:
        print(build(args.output.resolve(), args.tools.resolve()))


if __name__ == "__main__":
    main()
