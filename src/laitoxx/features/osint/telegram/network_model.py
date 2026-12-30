from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from telethon import utils
from telethon.tl import types

from .profile import brief, when
from .public_pages import Place

MESSAGES, GIFTS = 5, 10
POPULAR = 1000
CROWD = 50_000
PLACES = 10 ** 15


def key_of(peer: Any) -> int:
    # I use marked identifiers, because a user and a channel can have equal numbers.
    return utils.get_peer_id(peer)


@dataclass
class Link:
    source: int
    target: int
    kind: str
    count: int = 0
    stars: int = 0
    dates: list[datetime] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    gifts: list[str] = field(default_factory=list)

    def report(self) -> dict:
        dates = sorted(self.dates)
        return {"from": self.source, "to": self.target, "kind": self.kind, "count": self.count, "stars": self.stars,
                "first": when(dates[0]) if dates else "", "last": when(dates[-1]) if dates else "",
                "messages": self.messages, "gifts": self.gifts}


@dataclass
class Holder:
    total: int = 0
    read: int = 0
    hidden: int = 0
    wallets: set[str] = field(default_factory=set)


class Network:
    def __init__(self) -> None:
        self.entities: dict[int, Any] = {}
        self.links: dict[tuple[int, int, str], Link] = {}
        self.neighbors: dict[int, set[int]] = defaultdict(set)
        self.holders: dict[int, Holder] = {}
        self.unread: dict[int, str] = {}
        self.places: dict[int, Place] = {}
        self.members: dict[int, int] = {}
        self._seen: set[tuple] = set()

    def learn(self, entities) -> None:
        for entity in entities:
            if isinstance(entity, (types.User, types.Channel)) and not getattr(entity, "min", False):
                self.entities[key_of(entity)] = entity

    def connect(self, source: int, target: int, kind: str, date: datetime | None = None, stars: int = 0, message: str = "",
                gift: str = "", mark: tuple = (), count: int = 1) -> None:
        # I count one gift once, because the same gift can appear in several lists.
        if source == target or mark and mark in self._seen:
            return
        if mark:
            self._seen.add(mark)
        link = self.links.setdefault((source, target, kind), Link(source, target, kind))
        link.count += count
        link.stars += stars
        if date:
            link.dates.append(date)
        if message and len(link.messages) < MESSAGES:
            link.messages.append(message[:300])
        if gift and len(link.gifts) < GIFTS and gift not in link.gifts:
            link.gifts.append(gift)
        self.neighbors[source].add(target)
        self.neighbors[target].add(source)

    def add_gifts(self, holder: int, answer: Any) -> None:
        self.learn((*answer.users, *answer.chats))
        state = self.holders.setdefault(holder, Holder())
        state.total = max(state.total, answer.count)
        for saved in answer.gifts:
            state.read += 1
            state.hidden += saved.from_id is None
            text = saved.message.text if saved.message else ""
            if isinstance(saved.gift, types.StarGiftUnique):
                self._add_unique(holder, state, saved, text)
            elif saved.from_id is not None:
                self.connect(key_of(saved.from_id), holder, "gift", saved.date, saved.gift.stars, text, saved.gift.title or "")

    def _add_unique(self, holder: int, state: Holder, saved: Any, text: str) -> None:
        gift, name = saved.gift, f"https://t.me/nft/{saved.gift.slug}"
        if gift.owner_address:
            state.wallets.add(gift.owner_address)
        if saved.from_id is not None:
            self.connect(key_of(saved.from_id), holder, "gift", saved.date, 0, text, name, (gift.slug, saved.date, holder))
        for detail in gift.attributes:
            if not isinstance(detail, types.StarGiftAttributeOriginalDetails):
                continue
            first = key_of(detail.recipient_id)
            if detail.sender_id is not None:
                note = detail.message.text if detail.message else ""
                self.connect(key_of(detail.sender_id), first, "gift", detail.date, 0, note, name, (gift.slug, detail.date, first))
            self.connect(first, holder, "transfer", None, 0, "", name, (gift.slug, "transfer", holder))

    def popular(self) -> set[int]:
        # I do not connect people through a profile that receives gifts from thousands of strangers.
        return {key for key, holder in self.holders.items() if holder.total >= POPULAR}

    def crowded(self) -> set[int]:
        # I treat a big public channel or group the same way: thousands of strangers link to it.
        big = {key for key, entity in self.entities.items() if (getattr(entity, "participants_count", None) or 0) >= CROWD}
        return self.popular() | big | {key for key, count in self.members.items() if count >= CROWD}

    def add_place(self, place: Place) -> int:
        # I give a page without a known ID its own number outside the range of Telegram.
        key = -PLACES * 9 - len(self.places)
        self.places[key], self.members[key] = place, place.members
        return key

    def person(self, key: int) -> bool:
        # I count only users: channels, groups and bots are places where people meet.
        return key > 0 and not getattr(self.entities.get(key), "bot", False)

    def own(self, key: int) -> set[int]:
        return {key} | {target for source, target, kind in self.links if source == key and kind == "personal_channel"}

    def linked_places(self, key: int) -> set[int]:
        own = self.own(key)
        return {target for source, target, kind in self.links if source in own and kind == "link"} | own - {key}

    def shared_wallets(self, first: int, second: int) -> set[str]:
        # I skip wallets of three or more people, because such a wallet belongs to a service and not to a person.
        own, theirs = (self.holders[key].wallets if key in self.holders else set() for key in (first, second))
        return {wallet for wallet in own & theirs if sum(wallet in holder.wallets for holder in self.holders.values()) == 2}

    def describe(self, key: int) -> dict:
        entity, place = self.entities.get(key), self.places.get(key)
        if place is not None:
            return {"kind": place.kind, "id": None, "title": place.title, "username": place.username}
        if entity is None:
            return {"kind": "user" if key > 0 else "channel", "id": utils.resolve_id(key)[0], "title": "", "username": ""}
        return brief(entity)
