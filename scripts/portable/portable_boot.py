from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    logs = root / "data" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    os.chdir(root / "app")
    with (logs / "portable-launch.log").open("a", encoding="utf-8", buffering=1) as log:
        sys.stdout = log
        sys.stderr = log
        try:
            if "--self-test" in sys.argv:
                from portable_check import run

                return run(root)
            from laitoxx.app.bootstrap import main as launch

            launch()
            return 0
        except SystemExit as error:
            return int(error.code or 0)
        except BaseException:
            traceback.print_exc()
            if "--self-test" not in sys.argv:
                import ctypes

                ctypes.windll.user32.MessageBoxW(None, f"Startup failed. See {logs / 'portable-launch.log'}",
                                               "Laitoxx Portable", 0x10)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
