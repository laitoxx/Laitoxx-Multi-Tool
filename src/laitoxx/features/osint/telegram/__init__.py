from __future__ import annotations


def telegram_tool(data=None) -> dict:
    # I leave the tool to its window and to the command line, because both ask for the password of the storage.
    raise RuntimeError("Open the Telegram Worker window or use cli.py telegram-profile")


__all__ = ["telegram_tool"]
