from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from telethon.tl import functions, types

from .errors import TelegramError
from .network_model import Network, key_of
from .profile import when

_SLUG = re.compile(r"(?:(?:https?://)?t\.me/nft/|tg://nft\?slug=)?([A-Za-z0-9][A-Za-z0-9_-]*-\d+)/?", re.IGNORECASE)
_TRAITS = {types.StarGiftAttributeModel: "model", types.StarGiftAttributePattern: "symbol", types.StarGiftAttributeBackdrop: "backdrop"}


def parse_gift(value: str) -> str:
    match = _SLUG.fullmatch(value.strip())
    if match is None:
        raise TelegramError("gift_link")
    return match.group(1)


async def collect_gift(client: Any, slug: str) -> dict:
    answer = await client(functions.payments.GetUniqueStarGiftRequest(slug))
    gift, known = answer.gift, Network()
    known.learn((*answer.users, *answer.chats))

    def person(peer: Any) -> dict | None:
        return known.describe(key_of(peer)) if peer is not None else None

    report = {
        "gift": gift.slug, "title": gift.title, "number": gift.num, "link": f"https://t.me/nft/{gift.slug}", "model": "", "symbol": "",
        "backdrop": "", "issued": gift.availability_issued, "owner": person(gift.owner_id or gift.host_id), "owner_name": gift.owner_name or "",
        "owner_wallet": gift.owner_address or "", "item_address": gift.gift_address or "", "first_sender": None, "first_owner": None,
        "sent_at": "", "message": "", "collected_at": when(datetime.now(UTC)),
    }
    for item in gift.attributes:
        if type(item) in _TRAITS:
            report[_TRAITS[type(item)]] = item.name
        elif isinstance(item, types.StarGiftAttributeOriginalDetails):
            report |= {"first_sender": person(item.sender_id), "first_owner": person(item.recipient_id), "sent_at": when(item.date),
                       "message": item.message.text if item.message else ""}
    return report
