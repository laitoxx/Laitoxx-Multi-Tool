from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from telethon import utils
from telethon.tl import types

from .errors import TelegramError
from .profile import brief, usernames, when

LIMIT = 500


def _media(message: Any) -> str:
    if message.media is None:
        return ""
    if message.file is not None and message.file.name:
        return f"file {message.file.name}"
    return type(message.media).__name__.removeprefix("MessageMedia").casefold()


def _forward(message: Any) -> str:
    forward = message.forward
    if forward is None:
        return ""
    source = forward.chat or forward.sender
    name = utils.get_display_name(source) if source else forward.from_name or ""
    names = usernames(source) if source else []
    return f"{name} (@{names[0]})" if names else name or "hidden"


def describe_message(message: Any, chat: str) -> dict:
    sender = message.sender
    return {
        "id": message.id, "date": when(message.date), "edited": when(message.edit_date), "sender": brief(sender) if sender else None,
        "text": message.message or "", "media": _media(message), "forwarded_from": _forward(message), "views": message.views,
        "forwards": message.forwards, "replies": getattr(message.replies, "replies", None), "reply_to": message.reply_to_msg_id,
        "link": f"https://t.me/{chat}/{message.id}",
    }


def summarize(rows: list[dict]) -> dict:
    authors, names = Counter(), {}
    for row in rows:
        if row["sender"]:
            authors[row["sender"]["id"]] += 1
            names[row["sender"]["id"]] = row["sender"]
    hours = Counter(int(row["date"][11:13]) for row in rows)
    return {"authors": [{**names[key], "messages": count} for key, count in authors.most_common(20)],
            "hours_utc": [hours[hour] for hour in range(24)]}


async def collect_messages(client: Any, chat: Any, query: str, author: Any, limit: int) -> dict:
    # I read only public groups and channels, so a request can never reach the private conversations of the account.
    names = usernames(chat)
    if not isinstance(chat, types.Channel) or not names:
        raise TelegramError("not_public")
    rows = []
    async for message in client.iter_messages(chat, limit=max(1, min(limit, LIMIT)), search=query or None, from_user=author):
        if isinstance(message, types.Message):
            rows.append(describe_message(message, names[0]))
    return {"chat": brief(chat), "query": query, "author": brief(author) if author else None, "messages": rows, **summarize(rows),
            "collected_at": when(datetime.now(UTC))}
