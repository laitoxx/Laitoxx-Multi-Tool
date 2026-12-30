from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from laitoxx.core.external_tools import missing_after_verification, normalize_external_tool_error, run_external_tool  # noqa: E402
from laitoxx.core.settings.network_manager import NetworkManager  # noqa: E402

VERSION = "0.3.0"


def install_grammpars(destination: Path) -> Path:
    if NetworkManager.is_active():
        raise RuntimeError("Cargo cannot follow the application proxy rules. Install grammpars before enabling the proxy")
    if shutil.which("cargo") is None:
        raise RuntimeError("Rust 1.89 or newer is required: https://rustup.rs. Only the import of .session files needs grammpars")
    destination = destination.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    name = "grammpars.exe" if os.name == "nt" else "grammpars"
    with tempfile.TemporaryDirectory(prefix="laitoxx-grammpars-") as temporary:
        # I rely on Cargo to compare the downloaded sources with the checksums of the registry and of the lock file.
        run_external_tool(
            "Cargo", ["cargo", "install", "grammpars", "--version", f"={VERSION}", "--locked", "--root", temporary], check=True)
        installed = destination / name
        try:
            shutil.copy2(Path(temporary) / "bin" / name, installed)
        except OSError as error:
            raise normalize_external_tool_error("grammpars", installed, "be installed", error) from error
    if not installed.is_file():
        raise missing_after_verification("grammpars", installed, "start its installation check")
    answer = run_external_tool("grammpars", [str(installed), "--version"], capture_output=True, text=True, timeout=20, check=True)
    if answer.stdout.split() != ["grammpars", VERSION]:
        raise RuntimeError(f"Unexpected answer of grammpars: {answer.stdout.strip()[:200]}")
    print(f"grammpars {VERSION} installed: {installed}")
    return installed


def main() -> int:
    NetworkManager.apply()
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", type=Path, required=True)
    args = parser.parse_args()
    try:
        install_grammpars(args.dest)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"[ERROR] grammpars installation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
