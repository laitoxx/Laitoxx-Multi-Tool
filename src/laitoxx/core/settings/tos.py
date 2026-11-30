import getpass
import hashlib
import os
import socket

from .paths import TOS_FILE


def _machine_token() -> str:

    raw = f"{socket.gethostname()}::{getpass.getuser()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def is_accepted() -> bool:
    token = _machine_token()
    if os.path.exists(TOS_FILE):
        with open(TOS_FILE, encoding="utf-8") as f:
            return f.read().strip() == token
    return False


def mark_accepted():
    token = _machine_token()
    os.makedirs(os.path.dirname(TOS_FILE), exist_ok=True)
    with open(TOS_FILE, "w", encoding="utf-8") as f:
        f.write(token)
