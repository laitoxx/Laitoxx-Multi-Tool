from __future__ import annotations

import getpass
import os
import subprocess
import sys
from pathlib import Path

import laitoxx


def ask_in_terminal() -> str:
    return getpass.getpass("Password of the Telegram storage: ") if sys.stdin and sys.stdin.isatty() else ""


def ask_in_window() -> str:
    # I open the window in a separate process, because the streams of the server belong to the AI assistant.
    source = str(Path(laitoxx.__file__).resolve().parents[1])
    environment = {**os.environ, "PYTHONPATH": source, "PYTHONIOENCODING": "utf-8"}
    try:
        answer = subprocess.run(
            [sys.executable, "-m", "laitoxx.interfaces.gui.telegram_password_prompt"], stdin=subprocess.DEVNULL, capture_output=True,
            encoding="utf-8", timeout=180, env=environment, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return answer.stdout.rstrip("\r\n") if answer.returncode == 0 else ""
