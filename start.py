import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"


def _child_environment() -> dict[str, str]:

    environment = os.environ.copy()
    current = environment.get("PYTHONPATH", "")
    src = os.path.normcase(os.path.abspath(SRC_DIR))
    inherited = [item for item in current.split(os.pathsep) if item]
    entries = [str(SRC_DIR), *(item for item in inherited if os.path.normcase(os.path.abspath(item)) != src)]
    environment["PYTHONPATH"] = os.pathsep.join(entries)
    return environment


def _venv_python() -> Path:
    relative = Path("venv") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    executable = PROJECT_ROOT / relative
    if os.name == "nt":
        windowed = executable.with_name("pythonw.exe")
        if windowed.is_file():
            return windowed
    return executable


def _error(message: str) -> None:
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "Laitoxx", 0x10)
    else:
        print(message, file=sys.stderr)


def main() -> None:
    if not (3, 11) <= sys.version_info[:2] < (3, 15):
        _error("Laitoxx requires Python 3.11 through 3.14. Run the installer with a supported interpreter.")
        raise SystemExit(1)
    python_executable = _venv_python()
    if not python_executable.is_file():
        _error(f"Virtual environment not found at {python_executable}.\nRun install.bat or install.sh first.")
        raise SystemExit(1)
    command = [str(python_executable), str(PROJECT_ROOT / "gui.py"), *sys.argv[1:]]
    try:
        result = subprocess.run(command, cwd=PROJECT_ROOT, env=_child_environment(), check=False)
        raise SystemExit(result.returncode)
    except OSError as exc:
        _error(str(exc))
        raise SystemExit(1) from exc
    except KeyboardInterrupt:
        raise SystemExit(0) from None


if __name__ == "__main__":
    main()
