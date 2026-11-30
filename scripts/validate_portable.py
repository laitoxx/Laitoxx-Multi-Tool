from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

AUDITS = (
    "runtime_core_audit.py",
    "runtime_plugin_system_audit.py",
    "runtime_steganography_audit.py",
    "runtime_text_cipher_audit.py",
    "runtime_localization_audit.py",
    "runtime_network_routing_audit.py",
    "runtime_managed_map_audit.py",
    "runtime_gui_audit.py",
    "runtime_photo_geo_audit.py",
    "runtime_photo_screen_audit.py",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--logs", type=Path, default=Path("cache/portable-validation/final"))
    parser.add_argument("--only", action="append", choices=("self-test", *AUDITS))
    args = parser.parse_args()
    root = args.bundle.resolve()
    args.logs.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    windows = Path(environment["WINDIR"])
    environment.update(PATH=str(windows / "System32") + os.pathsep + str(windows),
                       PYTHONHOME="Z:/unavailable-python", PYTHONPATH="Z:/unavailable-source",
                       QT_PLUGIN_PATH="Z:/unavailable-qt", QT_QPA_PLATFORM="windows")
    commands = [("self-test", [str(root / "Laitoxx.exe"), "--self-test"])]
    commands += [(name, [str(root / "runtime" / "python.exe"), "-I", "-X", "utf8",
                        str(root / "app" / "scripts" / name)]) for name in AUDITS]
    if args.only:
        commands = [(name, command) for name, command in commands if name in args.only]
    results = []
    for name, command in commands:
        started = time.monotonic()
        # I exercise the real Windows plugin in the hidden smoke test and offscreen widgets in the broad audit.
        environment["QT_QPA_PLATFORM"] = "windows" if name == "self-test" else "offscreen"
        with (args.logs / (name + ".log")).open("wb") as log:
            process = subprocess.Popen(command, cwd=windows, env=environment, stdout=log, stderr=log,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                code = process.wait(timeout=600 if name == "self-test" else 180)
            except subprocess.TimeoutExpired:
                subprocess.run([str(windows / "System32" / "taskkill.exe"), "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, check=False)
                process.wait(timeout=10)
                code = -1
        result = {"name": name, "exit_code": code, "seconds": round(time.monotonic() - started, 2)}
        results.append(result)
        print(json.dumps(result), flush=True)
    report = {"bundle": str(root), "passed": all(item["exit_code"] == 0 for item in results), "results": results}
    (args.logs / "validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
