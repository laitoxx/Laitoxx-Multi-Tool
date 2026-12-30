from __future__ import annotations

import asyncio
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

import requests
from telethon import errors
from telethon.tl import functions, types

from .images import PARALLEL, collect_avatars, gather
from .network_model import Network, key_of
from .profile import usernames
from .public_pages import Place, names_in, read_photo, read_place

POSTS = 100
PER_OWNER = 15
MAX_PAGES = 40


def post_names(message: Any) -> list[str]:
    texts = [getattr(message, "message", "") or ""]
    texts += [item.url for item in getattr(message, "entities", None) or [] if isinstance(item, types.MessageEntityTextUrl)]
    for row in getattr(getattr(message, "reply_markup", None), "rows", None) or []:
        texts += [button.type.url for button in row.buttons if isinstance(button.type, types.InlineButtonTypeUrl)]
    return names_in(texts)


class LinkCollector:
    def __init__(self, network: Network, ask: Callable[[Any], Awaitable[Any]], cancelled: Callable[[], bool],
                 read: Callable[[str], Place | None] = read_place):
        self.network, self.ask, self.cancelled, self.read = network, ask, cancelled, read
        self.found: dict[int, Counter] = defaultdict(Counter)
        self.channels: set[int] = set()
        self.pages: dict[str, Place | None] = {}
        self.failed = 0

    def add(self, owner: int, names: list[str]) -> None:
        self.found[owner].update(names)

    async def read_channel(self, key: int) -> None:
        entity = self.network.entities.get(key)
        if key in self.channels or not isinstance(entity, types.Channel) or not usernames(entity):
            return
        self.channels.add(key)
        try:
            result = await self.ask(functions.channels.GetFullChannelRequest(entity))
            posts = await self.ask(functions.messages.GetHistoryRequest(
                entity, offset_id=0, offset_date=None, add_offset=0, limit=POSTS, max_id=0, min_id=0, hash=0))
        except errors.RPCError:
            return
        self.network.learn((*result.chats, *posts.chats, *posts.users))
        chats = {key_of(chat): chat for chat in (*result.chats, *posts.chats)}
        self.add(key, names_in([result.full_chat.about]))
        discussion = next((chat for chat in result.chats if chat.id == getattr(result.full_chat, "linked_chat_id", None)), None)
        self.add(key, [name.casefold() for name in usernames(discussion)[:1]] if discussion else [])
        for message in posts.messages:
            self.add(key, post_names(message))
            origin = getattr(getattr(message, "fwd_from", None), "from_id", None)
            source = chats.get(key_of(origin)) if isinstance(origin, types.PeerChannel) else None
            self.add(key, [name.casefold() for name in usernames(source)[:1]] if source else [])

    def _known(self) -> dict[str, int]:
        return {name.casefold(): key for key, entity in self.network.entities.items() for name in usernames(entity)}

    def _queue(self, first: list[int]) -> list[str]:
        # I read pages linked by the source first, then pages linked by several people.
        known, owners, order = self._known(), Counter(), {}
        for owner, names in self.found.items():
            for name, _count in names.most_common(PER_OWNER):
                if known.get(name, -1) < 0:
                    owners[name] += 1
                    order[name] = min(order.get(name, 1), owner not in first)
        return sorted(owners, key=lambda name: (order[name], -owners[name], name))[:MAX_PAGES]

    async def read_pages(self, first: list[int]) -> None:
        # I read public pages on t.me, because Telegram blocks an account for minutes after a few searches by username.
        gate = asyncio.Semaphore(PARALLEL)

        async def load(name: str) -> None:
            async with gate:
                if self.cancelled():
                    return
                try:
                    self.pages[name] = await asyncio.to_thread(self.read, name)
                except (requests.RequestException, OSError, ValueError):
                    self.failed += 1

        await gather(load(name) for name in self._queue(first))

    def join(self) -> None:
        known = self._known()
        for name, place in self.pages.items():
            if place is not None and name not in known:
                known[name] = self.network.add_place(place)
            elif place is not None:
                self.network.members[known[name]] = place.members
        for name, place in self.pages.items():
            if place is not None:
                self.add(known[name], list(place.links))
        for owner, names in self.found.items():
            for name, count in names.items():
                key = known.get(name)
                if key is not None:
                    self.network.connect(owner, key, "mention" if key > 0 else "link", count=count)

    async def pictures(self, client: Any, keys: list[int]) -> dict[int, str]:
        entities = {key: self.network.entities[key] for key in keys if key in self.network.entities}
        result = await collect_avatars(client, entities, self.cancelled)
        gate = asyncio.Semaphore(PARALLEL)

        async def load(key: int) -> None:
            async with gate:
                picture = "" if self.cancelled() else await asyncio.to_thread(read_photo, self.network.places[key])
                if picture:
                    result[key] = picture

        await gather(load(key) for key in keys if key in self.network.places)
        return result
