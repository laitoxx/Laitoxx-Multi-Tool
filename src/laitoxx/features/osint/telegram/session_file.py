from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from telethon.crypto import AuthKey
from telethon.sessions import SQLiteSession, StringSession

from laitoxx.core.external_tools import run_external_tool
from laitoxx.core.settings.paths import TOOLS_DIR

from .errors import TelegramError

TELETHON_SCHEMA = 8


def find_converter() -> Path | None:
    name = "grammpars.exe" if os.name == "nt" else "grammpars"
    configured, located = os.getenv("LAITOXX_GRAMMPARS_PATH", "").strip(), shutil.which("grammpars")
    candidates = (
        configured, TOOLS_DIR / name, Path(sys.executable).parent / name, Path(sys.executable).parent / "tools" / name,
        Path(sys.prefix) / ("Scripts" if os.name == "nt" else "bin") / name, located,
    )
    return next((Path(item).resolve() for item in candidates if item and Path(item).is_file()), None)


def _copy(source: Path, target: Path) -> None:
    # I read the original without write access, so another program can keep using it.
    with closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as origin, closing(sqlite3.connect(target)) as copy:
        origin.backup(copy)


def detect_format(path: Path) -> tuple[str, int]:
    with closing(sqlite3.connect(path)) as database:
        tables = {row[0] for row in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if {"dc_home", "dc_option"} <= tables:
            return "grammers", database.execute("PRAGMA user_version").fetchone()[0]
        if {"version", "sessions"} <= tables:
            cursor = database.execute("SELECT * FROM version LIMIT 1")
            row = cursor.fetchone()
            kind = {"version": "telethon", "number": "pyrogram"}.get(cursor.description[0][0])
            if kind and row:
                return kind, row[0]
    raise TelegramError("session_file")


def _convert(converter: Path, source: Path, target: Path, kind: str) -> None:
    # I pass an API ID, because the converter refuses equal formats without it; Telethon files do not store the value.
    command = [str(converter), "convert", "--input", str(source), "--from", kind, "--output", str(target), "--to", "telethon", "--api-id", "1"]
    result = run_external_tool(
        "grammpars", command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode or not target.is_file():
        raise TelegramError("session_convert", detail=result.stderr.strip().removeprefix("error: ")[:300])


def read_session_file(path: str | Path) -> tuple[StringSession, str]:
    source = Path(path)
    if (converter := find_converter()) is None:
        raise TelegramError("converter_missing")
    with tempfile.TemporaryDirectory(prefix="laitoxx-session-") as directory:
        copy, target = Path(directory) / "source.session", Path(directory) / "result.session"
        try:
            _copy(source, copy)
            kind, version = detect_format(copy)
            if kind == "telethon" and version < TELETHON_SCHEMA:
                # I let Telethon update the old schema of the copy, because the converter reads only the current one.
                old = SQLiteSession(str(copy))
                old.save()
                old.close()
            _convert(converter, copy, target, kind)
            with closing(sqlite3.connect(target)) as database:
                dc, address, port, key = database.execute("SELECT dc_id, server_address, port, auth_key FROM sessions").fetchone()
        except sqlite3.Error as error:
            raise TelegramError("session_file") from error
    session = StringSession()
    session.set_dc(dc, address, port)
    session.auth_key = AuthKey(key)
    return session, kind
