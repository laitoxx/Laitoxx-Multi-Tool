from __future__ import annotations

import re
from collections.abc import Callable
from importlib import import_module

from laitoxx.app.command_views import filled
from laitoxx.app.telegram_network import network_view
from laitoxx.core.localization.i18n import TRANSLATIONS

TARGET = ("@username, t.me link, invite link, phone number in the international format or numeric ID. "
          "An ID works only for accounts already seen in earlier answers of this server")
DC_NOTE = "dc is the data center that stores the profile photo, usually the home data center of the account. Without a visible photo it is unknown"


def _worker():
    return import_module("laitoxx.app.telegram_access").telegram_worker()


def explained(run: Callable, failure: type[Exception]) -> Callable:
    def call(args: dict, cancelled: Callable[[], bool]) -> dict:
        try:
            errors = import_module("laitoxx.features.osint.telegram.errors")
        except ImportError as error:
            raise failure("Telethon is not installed: pip install -r requirements.txt") from error
        try:
            return run(args, cancelled)
        except errors.TelegramError as error:
            text = TRANSLATIONS["en"][f"tg_error_{error.code}"]
            raise failure(text.format(**error.values)) from error

    return call


def accounts(_args: dict, _cancelled: Callable[[], bool]) -> dict:
    # I leave out phone numbers and keys, because the list goes to the AI assistant.
    keys = ("id", "name", "username", "dc")
    return {"accounts": [{key: item[key] for key in keys} for item in _worker().vault.accounts()]}


def profile(args: dict, cancelled: Callable[[], bool]) -> dict:
    return _worker().profile(args["target"], args["account"], cancelled)


def messages(args: dict, cancelled: Callable[[], bool]) -> dict:
    return _worker().messages(args["chat"], args["query"], args["author"], args["limit"], args["account"], cancelled)


def network(args: dict, cancelled: Callable[[], bool]) -> dict:
    compared = [item for item in re.split(r"[\s,;]+", args["compare"]) if item]
    report = _worker().network(args["target"], compared, args["depth"], args["profiles"], args["account"], cancelled, links=args["links"])
    return import_module("laitoxx.app.telegram_ton").with_transfers(report, cancelled) if args["transfers"] else report


def photos(args: dict, cancelled: Callable[[], bool]) -> dict:
    return _worker().photos(args["target"], args["account"], cancelled)


def gift(args: dict, cancelled: Callable[[], bool]) -> dict:
    return _worker().gift(args["gift"], args["account"], cancelled)


def connections_view(report: dict) -> dict:
    return filled(network_view(report))


def profile_view(report: dict) -> dict:
    return filled({**report, "dc_note": DC_NOTE})


def messages_view(report: dict) -> dict:
    rows = [{**{key: value for key, value in row.items() if key != "sender"}, "text": row["text"][:2000],
             "from": (row["sender"]["username"] or row["sender"]["title"] or row["sender"]["id"]) if row["sender"] else ""}
            for row in report["messages"]]
    return filled({**report, "messages": rows, "count": len(rows)})
