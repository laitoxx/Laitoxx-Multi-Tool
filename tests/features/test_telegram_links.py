from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import requests
from telethon.tl import functions, types

from laitoxx.app.reporting import data_report
from laitoxx.app.telegram_network import network_graph, network_view
from laitoxx.features.osint.telegram.network import Collector, Options
from laitoxx.features.osint.telegram.network_links import LinkCollector, post_names
from laitoxx.features.osint.telegram.network_model import Network
from laitoxx.features.osint.telegram.public_pages import Place, names_in, parse_page
from laitoxx.shared.reports import render_html

DAY = datetime(2024, 1, 1, tzinfo=UTC)
PEOPLE = {key: types.User(id=key, access_hash=key, first_name=name, username=name)
          for key, name in {1: "root_user", 2: "friend", 3: "stranger", 4: "lonely"}.items()}
CHANNELS = {key: types.Channel(id=key, title=name, photo=types.ChatPhotoEmpty(), date=DAY, access_hash=key, username=name, broadcast=True)
            for key, name in {11: "rootchannel", 12: "friendchannel"}.items()}
ABOUT = {1: "my chat t.me/smallclub and t.me/+secretinvite", 2: "also @smallclub", 3: "reading @hugenews", 4: ""}
OWN = {1: 11, 2: 12}
POSTS = {11: ["read @friendchannel", "news @hugenews", "@friendchannel again"], 12: ["thanks to https://t.me/rootchannel/5"]}
PLACES = {
    "smallclub": Place("group", "Small club", "smallclub", 120), "hugenews": Place("channel", "Huge news", "hugenews", 2_000_000),
}


class Client:
    async def __call__(self, request):
        if isinstance(request, functions.payments.GetSavedStarGiftsRequest):
            senders = (2, 3, 4) if getattr(request.peer, "id", 0) == 1 else ()
            gifts = [types.SavedStarGift(date=DAY, from_id=types.PeerUser(key), gift=types.StarGift(id=1, sticker=None, stars=50, convert_stars=40))
                     for key in senders]
            return types.payments.SavedStarGifts(count=len(gifts), gifts=gifts, chats=[], users=list(PEOPLE.values()), next_offset=None)
        if isinstance(request, functions.users.GetFullUserRequest):
            key = request.id.id
            return SimpleNamespace(users=[], chats=[CHANNELS[OWN[key]]] if key in OWN else [], full_user=SimpleNamespace(
                about=ABOUT[key], birthday=None, personal_channel_id=OWN.get(key)))
        if isinstance(request, functions.stories.GetPinnedStoriesRequest):
            return SimpleNamespace(users=[], chats=[], stories=[])
        if isinstance(request, functions.channels.GetFullChannelRequest):
            return SimpleNamespace(chats=[request.channel], full_chat=SimpleNamespace(about="", linked_chat_id=None))
        if isinstance(request, functions.messages.GetHistoryRequest):
            posts = [types.Message(id=number, peer_id=types.PeerChannel(request.peer.id), date=DAY, message=text)
                     for number, text in enumerate(POSTS[request.peer.id])]
            return SimpleNamespace(chats=[], users=[], messages=posts)
        raise AssertionError(request)


def collect(monkeypatch, read=PLACES.get, links=True):
    monkeypatch.setattr("laitoxx.features.osint.telegram.network.PAUSE", 0)
    monkeypatch.setattr(LinkCollector.__init__, "__defaults__", (read,))
    collector = Collector(Client(), Options(2, 20, links), lambda: False, lambda _done, _limit: None)
    return asyncio.run(collector.run(PEOPLE[1], []))


def signs(report, username):
    person = next((item for item in report["people"] if item["username"] == username), None)
    return {item["code"]: item for item in person["reasons"]} if person else {}


def test_only_public_names_are_taken():
    text = "@First_Name, https://t.me/second/12?single, t.me/s/third, tg://resolve?domain=fourth, fifth.t.me"
    assert names_in([text]) == ["first_name", "second", "third", "fourth", "fifth"]
    assert names_in(["t.me/+AbCdEfGh t.me/joinchat/AAAA t.me/c/123/4 t.me/addstickers/Pack mail@example.com @abc site.com/@user"]) == []


def test_links_hidden_in_a_post_are_read():
    message = types.Message(id=1, peer_id=types.PeerChannel(1), date=DAY, message="look here", entities=[
        types.MessageEntityTextUrl(0, 4, "https://t.me/hidden_one")], reply_markup=types.ReplyInlineMarkup([
            types.KeyboardInlineButtonRow([types.KeyboardInlineButton("open", types.InlineButtonTypeUrl("https://t.me/button_one"))])]))
    assert post_names(message) == ["hidden_one", "button_one"]


def test_public_pages_of_people_and_bots_are_skipped():
    page = '<meta property="og:title" content="{}"><div class="tgme_page_extra">{}</div><a href="https://t.me/partner">x</a>'
    group = parse_page("club", page.format("A &amp; B", "1 234 members, 5 online"))
    assert (group.kind, group.title, group.members, group.links) == ("group", "A & B", 1234, {"partner"})
    assert parse_page("person", page.format("Person", "@person")) is None
    assert parse_page("robot", page.format("Robot", "7 798 323 monthly users")) is None
    counter = '<span class="counter_value">8.88M</span> <span class="counter_type">subscribers</span>'
    assert parse_page("news", counter).members == 8_880_000


def test_links_connect_people(monkeypatch):
    report = collect(monkeypatch)
    friend = signs(report, "friend")
    assert "links_mutual" in friend
    assert friend["places"]["count"] == 1 and friend["places"]["names"] == "@smallclub"
    assert next(item for item in report["people"] if item["username"] == "friend")["strength"] == "strong"
    assert friend.get("shared") is None


def test_channels_and_groups_are_not_people(monkeypatch):
    report = collect(monkeypatch)
    assert {item["username"] for item in report["people"]} == {"friend", "stranger", "lonely"}
    places = {item["username"]: item for item in report["places"]}
    assert {"rootchannel", "friendchannel", "smallclub"} <= set(places)
    assert all("strength" not in item for item in places.values())
    codes = {reason["code"]: reason for reason in places["smallclub"]["reasons"]}
    assert codes["around"]["names"] == "@friend" and not {"shared", "places"} & set(codes)
    assert "personal_channel" in {reason["code"] for reason in places["rootchannel"]["reasons"]}
    assert all(key > 0 for circle in report["circles"] for key in circle)
    view = network_view(report)
    assert view["people_total"] == 3 and all(item["id"] < 10 for item in view["people"])
    assert {item["kind"] for item in view["channels_groups_and_bots"]} == {"channel", "group"}
    types_shown = {node.label: node.node_type for node in network_graph(report).nodes}
    assert types_shown["@friend"] == "Person" and types_shown["@rootchannel"] == "TelegramChannel"
    assert types_shown["@smallclub"] == "TelegramGroup"
    html = render_html(data_report("telegram", report))
    assert "Channels, groups and bots" in html and "Links between people" in html


def test_bots_are_not_people():
    network = Network()
    network.learn([types.User(id=5, access_hash=5, first_name="Helper", username="helper_bot", bot=True), PEOPLE[1]])
    assert network.person(1) and network.person(77) and not network.person(5) and not network.person(-100)


def test_a_huge_channel_does_not_connect_people(monkeypatch):
    stranger = signs(collect(monkeypatch), "stranger")
    assert not {"places", "shared", "links_mutual", "links_out", "links_in"} & set(stranger)


def test_links_can_be_turned_off(monkeypatch):
    report = collect(monkeypatch, links=False)
    assert all(link["kind"] != "link" for link in report["links"])


def test_a_failed_page_is_counted(monkeypatch):
    def fail(_name):
        raise requests.ConnectionError

    report = collect(monkeypatch, read=fail)
    assert report["coverage"]["pages_failed"] == 4 and "links_mutual" in signs(report, "friend")


def test_pictures_go_to_the_graph_but_not_to_the_assistant(monkeypatch):
    report = collect(monkeypatch)
    report["pictures"] = {report["source"]["key"]: "cGljdHVyZQ=="}
    assert network_graph(report).nodes[0].image == "cGljdHVyZQ=="
    assert "cGljdHVyZQ==" not in json.dumps(network_view(report))
