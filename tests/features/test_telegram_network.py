from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from telethon import errors
from telethon.tl import functions, types

from laitoxx.app.reporting import data_report
from laitoxx.app.telegram_network import network_graph, network_view
from laitoxx.features.osint.telegram import network, network_links
from laitoxx.features.osint.telegram.errors import TelegramError
from laitoxx.features.osint.telegram.network import Collector, Options
from laitoxx.features.osint.telegram.network_model import Network
from laitoxx.shared.reports import render_html

NAMES = {1: "root", 2: "friend", 3: "fanny", 4: "bridge", 5: "target", 6: "closed", 7: "maker"}
PEOPLE = {key: types.User(id=key, access_hash=key, first_name=name.title(), username=name) for key, name in NAMES.items()}


def gift(sender, day=1, month=1, message=""):
    return types.SavedStarGift(
        date=datetime(2024, month, day, tzinfo=UTC), from_id=sender and types.PeerUser(sender), name_hidden=sender is None,
        message=types.TextWithEntities(message, []) if message else None, gift=types.StarGift(id=1, sticker=None, stars=50, convert_stars=40))


def unique(slug, sender, recipient, wallet=""):
    details = types.StarGiftAttributeOriginalDetails(types.PeerUser(recipient), datetime(2024, 2, 1, tzinfo=UTC), types.PeerUser(sender))
    return types.SavedStarGift(date=datetime(2024, 3, 1, tzinfo=UTC), gift=types.StarGiftUnique(
        id=1, gift_id=1, title="Star", slug=slug, num=1, attributes=[details], availability_issued=1, availability_total=1,
        owner_address=wallet or None))


GIFTS = {
    1: [gift(2, 9, 3, "happy birthday"), gift(2, 1, 4), gift(2, 1, 5), gift(3), gift(None), gift(6), unique("star-1", 7, 4, "WALLET")],
    2: [gift(1), gift(4), gift(3)], 3: [gift(4), unique("star-1", 7, 4, "WALLET")], 4: [gift(5)], 5: [],
}


class Client:
    def __init__(self, flood=0):
        self.read, self.flood = [], flood

    async def __call__(self, request):
        if isinstance(request, functions.payments.GetSavedStarGiftsRequest):
            if self.flood and len(self.read) >= self.flood:
                raise errors.FloodWaitError(None, 900)
            key, start = request.peer.id, int(request.offset or 0)
            self.read.append(key)
            if key not in GIFTS:
                raise errors.RPCError(None, "CLOSED")
            rows = GIFTS[key][start:start + 4]
            following = str(start + 4) if start + 4 < len(GIFTS[key]) else None
            return types.payments.SavedStarGifts(count=len(GIFTS[key]), gifts=rows, chats=[], users=list(PEOPLE.values()), next_offset=following)
        if isinstance(request, functions.users.GetFullUserRequest):
            full = SimpleNamespace(about="work with @fanny, mail a@bridge.com" if request.id.id == 1 else "", birthday=types.Birthday(day=10, month=3), personal_channel_id=None)
            return SimpleNamespace(full_user=full, users=[], chats=[])
        if isinstance(request, functions.stories.GetPinnedStoriesRequest):
            return SimpleNamespace(users=[], chats=[], stories=[])
        raise AssertionError(request)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(network, "PAUSE", 0)
    monkeypatch.setattr(network_links.LinkCollector.__init__, "__defaults__", (lambda _name: None,))


def collect(client=None, depth=3, profiles=50, compared=(), cancelled=lambda: False):
    collector = Collector(client or Client(), Options(depth, profiles), cancelled, lambda _done, _limit: None)
    return asyncio.run(collector.run(PEOPLE[1], [PEOPLE[key] for key in compared]))


def people(report):
    return {item["username"]: (item["strength"], {reason["code"]: reason.get("count") for reason in item["reasons"]}) for item in report["people"]}


def test_connections_have_reasons_and_strength():
    client = Client()
    report = collect(client)
    found = people(report)
    assert found["friend"][0] == "strong" and {"mutual", "birthday", "message"} <= set(found["friend"][1]) and found["friend"][1]["gave"] == 3
    assert {"mention", "wallet", "shared"} <= set(found["fanny"][1]) and found["closed"] == ("weak", {"gave": 1})
    assert "transfer" in found["bridge"][1] and report["gifts"]["hidden"] == 2 and report["gifts"]["read"] == 7
    assert client.read.count(1) == 2 and client.read.count(2) == 1 and report["coverage"]["unread"] == 1 and not report["coverage"]["stopped"]


def test_same_collectible_gift_is_counted_once():
    found = Network()
    for holder in (1, 3):
        found.add_gifts(holder, SimpleNamespace(count=1, gifts=[GIFTS[holder][-1]], users=[], chats=[]))
    assert found.links[7, 4, "gift"].count == 1 and {key for key in found.links if key[2] == "transfer"} == {(4, 1, "transfer"), (4, 3, "transfer")}


def test_path_to_a_compared_profile():
    report = collect(compared=(5,))
    assert report["paths"] == [{"to": 5, "keys": [1, 4, 5]}] and report["people"][0]["username"] == "target"


def test_popular_profile_does_not_connect_people(monkeypatch):
    monkeypatch.setattr(Network, "popular", lambda _self: {4})
    report = collect(compared=(5,))
    assert report["paths"] == [{"to": 5, "keys": []}] and people(report)["friend"][1]["shared"] == 1


def test_limits_keep_what_is_found():
    client = Client()
    assert collect(client, profiles=2)["coverage"]["stopped"] == "limit" and len(set(client.read)) == 2
    client = Client()
    collect(client, depth=1)
    assert set(client.read) == {1}
    report = collect(Client(flood=2))
    assert report["coverage"]["stopped"] == "flood" and "friend" in people(report)
    assert collect(cancelled=lambda: True)["coverage"]["stopped"] == "cancelled"
    with pytest.raises(TelegramError):
        Options(4, 10)


def test_graph_report_and_answer_for_an_assistant():
    report = collect(compared=(5,))
    graph = network_graph(report)
    labels = {node.label for node in graph.nodes}
    assert {"@root", "@friend", "@bridge", "WALLET"} <= labels and len(graph.edges) >= len(report["links"])
    page = render_html(data_report("telegram", report))
    assert "happy birthday" in page and "They gave gifts to each other" in page
    answer = network_view(report)
    assert answer["paths"] == [{"to": "@target", "path": ["@root", "@bridge", "@target"]}] and "not proof" in answer["note"]
