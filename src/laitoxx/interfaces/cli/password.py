from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path

import laitoxx
from laitoxx.shared.secret_channel import receive_secret


def ask_in_terminal() -> str:
    return getpass.getpass("Password of the Telegram storage: ") if sys.stdin and sys.stdin.isatty() else ""


def ask_in_window() -> str:
    # I open the window in a separate process, because the streams of the server belong to the AI assistant.
    source = str(Path(laitoxx.__file__).resolve().parents[1])
    environment = {**os.environ, "PYTHONPATH": source, "PYTHONIOENCODING": "utf-8"}
    try:
        return receive_secret([sys.executable, "-m", "laitoxx.interfaces.gui.telegram_password_prompt"], environment)
    except OSError:
        return ""
