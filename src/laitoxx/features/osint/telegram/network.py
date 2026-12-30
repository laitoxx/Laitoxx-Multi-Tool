from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from telethon import errors
from telethon.tl import functions, types

from .errors import TelegramError
from .network_links import LinkCollector
from .network_model import Holder, Network, key_of
from .public_pages import names_in
from .relations import analyze

PAGE = 100
SOURCE_PAGES = 10
CONTACT_PAGES = 2
PAUSE = 0.6
MAX_WAIT = 60
MAX_PROFILES = 300
MAX_COMPARED = 5


@dataclass(frozen=True)
class Options:
    depth: int = 2
    profiles: int = 60
    links: bool = True
    pictures: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.depth <= 3 or not 1 <= self.profiles <= MAX_PROFILES:
            raise TelegramError("network_options", count=MAX_PROFILES)


class Stopped(Exception):
    pass


class Collector:
    def __init__(self, client: Any, options: Options, cancelled: Callable[[], bool], progress: Callable[[int, int], None]):
        self.client, self.options, self.cancelled, self.progress = client, options, cancelled, progress
        self.network = Network()
        self.distance: dict[int, int] = {}
        self.links = LinkCollector(self.network, self.ask, cancelled)
        self.limited = False
        self.birthday: Any = None
        self.stopped = ""

    async def ask(self, request: Any) -> Any:
        for attempt in range(2):
            if self.cancelled():
                raise Stopped("cancelled")
            await asyncio.sleep(PAUSE)
            try:
                return await self.client(request)
            except errors.FloodWaitError as error:
                if attempt or error.seconds > MAX_WAIT:
                    raise Stopped("flood") from error
                await asyncio.sleep(error.seconds + 1)
        raise Stopped("flood")

    async def read_gifts(self, key: int, pages: int) -> None:
        offset = ""
        self.network.holders.setdefault(key, Holder())
        for _page in range(pages):
            try:
                answer = await self.ask(functions.payments.GetSavedStarGiftsRequest(self.network.entities[key], offset=offset, limit=PAGE))
            except errors.RPCError as error:
                self.network.unread[key] = type(error).__name__
                return
            self.network.add_gifts(key, answer)
            offset = answer.next_offset
            if not offset:
                return

    async def read_profile(self, key: int) -> None:
        entity = self.network.entities[key]
        if isinstance(entity, types.User):
            result = await self.ask(functions.users.GetFullUserRequest(entity))
            full = result.full_user
            self.network.learn((*result.users, *result.chats))
            if self.distance[key] == 0:
                self.birthday = self.birthday or full.birthday
            self.links.add(key, names_in([full.about]))
            channel = next((key_of(item) for item in result.chats if item.id == full.personal_channel_id), None)
            if channel in self.network.entities:
                self.network.connect(key, channel, "personal_channel")
                self.distance.setdefault(channel, self.distance[key] + 1)
                if self.options.links:
                    await self.links.read_channel(channel)
        elif self.options.links:
            await self.links.read_channel(key)

    async def read_contact(self, key: int) -> None:
        if not self.options.links or self.limited:
            return
        try:
            await self.read_profile(key)
        except errors.RPCError:
            return
        except Stopped as reason:
            if str(reason) != "flood":
                raise
            # I continue with gifts, because Telegram limits full profiles separately.
            self.limited = True

    async def _read_stories(self, key: int) -> None:
        # I read only pinned stories: Telegram does not count this as a view, so the owner does not see the account.
        try:
            answer = await self.ask(functions.stories.GetPinnedStoriesRequest(self.network.entities[key], offset_id=0, limit=PAGE))
        except errors.RPCError:
            return
        self.network.learn((*answer.users, *answer.chats))
        for story in answer.stories:
            if not isinstance(story, types.StoryItem):
                continue
            self.links.add(key, names_in([story.caption]))
            for item in story.entities or []:
                if isinstance(item, types.MessageEntityMentionName):
                    self.network.connect(key, item.user_id, "story", story.date)
            origin = getattr(story.fwd_from, "from_peer", None)
            if origin is not None:
                self.network.connect(key, key_of(origin), "story", story.date)

    def _next(self) -> int | None:
        best, choice = (), None
        for key, distance in self.distance.items():
            entity = self.network.entities.get(key)
            if key in self.network.holders or entity is None or distance >= self.options.depth:
                continue
            if getattr(entity, "bot", None) or getattr(entity, "deleted", None):
                continue
            # I read gifts of a channel only when it belongs to the studied profile: donors of other channels are strangers.
            if not self.network.person(key) and not any(
                    key in self.network.own(item) for item, steps in self.distance.items() if steps == 0):
                continue
            around = self.network.neighbors[key]
            # I leave out distant people with a single link: they cannot connect the circle of the source.
            if distance >= 2 and len(around) < 2:
                continue
            gifts = sum(link.count for link in self.network.links.values() if key in (link.source, link.target)) if distance < 2 else 0
            rank = (-distance, len(around), gifts)
            if choice is None or rank > best:
                best, choice = rank, key
        return choice

    def _measure(self, key: int) -> None:
        if self.distance[key] and key in self.network.popular():
            return
        for other in self.network.neighbors[key]:
            self.distance[other] = min(self.distance.get(other, 9), self.distance[key] + 1)

    async def run(self, source: Any, compared: list[Any]) -> dict:
        self.network.learn([source, *compared])
        root, others = key_of(source), [key for key in map(key_of, compared) if key != key_of(source)]
        self.distance.update({root: 0, **dict.fromkeys(others, 0)})
        try:
            for number, key in enumerate((root, *others)):
                await self.read_profile(key)
                await self._read_stories(key)
                await self.read_gifts(key, SOURCE_PAGES)
                self._measure(key)
                self.progress(number + 1, self.options.profiles)
            while len(self.network.holders) < self.options.profiles and (key := self._next()) is not None:
                await self.read_contact(key)
                await self.read_gifts(key, CONTACT_PAGES)
                self._measure(key)
                self.progress(len(self.network.holders), self.options.profiles)
        except Stopped as reason:
            self.stopped = str(reason)
        else:
            if self._next() is not None:
                self.stopped = "limit"
        if self.options.links:
            await self.links.read_pages([key for item in (root, *others) for key in self.network.own(item)])
        self.links.join()
        report = analyze(self.network, root, others, self.birthday, self.stopped)
        report["coverage"] |= {"channels": len(self.links.channels), "pages": len(self.links.pages), "pages_failed": self.links.failed,
                               "profiles_limited": self.limited}
        if self.options.pictures:
            keys = [item["key"] for item in (report["source"], *report["people"], *report["places"], *report["others"])]
            report["pictures"] = await self.links.pictures(self.client, keys)
        return report
