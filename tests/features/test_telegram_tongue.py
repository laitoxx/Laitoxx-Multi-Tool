from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from telethon.tl import types

from laitoxx.app.reporting import data_report
from laitoxx.app.telegram_network import network_graph, network_view
from laitoxx.app.telegram_ton import with_transfers
from laitoxx.features.osint.telegram.errors import TelegramError
from laitoxx.features.osint.telegram.gift import collect_gift, parse_gift
from laitoxx.features.osint.tongue.domain.models import GiftIdentity
from laitoxx.features.osint.tongue.provider.toncenter import OperationCancelled, TonCenterError
from laitoxx.features.osint.tongue.telegram_gift import add_telegram_gift, prepare_gift
from laitoxx.features.osint.tongue.wallet_links import find_transfers
from laitoxx.shared.reports import render_html

A, B, C, D = (f"0:{letter * 64}" for letter in "abcd")


def message(target, value, time=1_700_000_000, **extra):
    return {"hash": f"{target}{value}{time}", "destination": target, "value": str(value), "created_at": str(time), **extra}


class Center:
    def __init__(self, rows):
        self.rows, self.asked = rows, []

    def paginate(self, _path, _key, params, _limit, _chunk):
        self.asked.append(params["source"])
        rows = self.rows[params["source"]]
        if isinstance(rows, Exception):
            raise rows
        return rows, {}

    def v3(self, _path, params):
        return {"records": [{"domain": params["domain"], "dns_wallet": self.domains.get(params["domain"])}]}

    domains = {"shop.ton": B}


def test_transfers_skip_dust_strangers_and_exchanges():
    ton = 1_000_000_000
    center = Center({
        A: [message(B, 2 * ton), message(B, 2 * ton), message(B, ton, 1_700_000_500), message(B, 1000), message(C, ton),
            message("0:" + "e" * 64, ton), message(B, 5 * ton, bounced=True)],
        B: TonCenterError("limit")})
    answer = find_transfers([A, B, C, "wrong"], client=center, exchanges=lambda _cancelled: {C})
    assert center.asked == [A, B] and answer["skipped"] == [C, "wrong"] and answer["partial"] == [B]
    assert [(item["from"], item["to"], item["count"], item["ton"]) for item in answer["transfers"]] == [(A, B, 2, 3.0)]
    named = find_transfers([A, "Shop.ton", "none.ton"], client=center, exchanges=lambda _cancelled: set())
    assert [item["to"] for item in named["transfers"]] == ["Shop.ton"] and named["skipped"] == ["none.ton"]
    stopped = find_transfers([A, B], client=Center({A: OperationCancelled("stop")}), exchanges=lambda _cancelled: set())
    assert stopped["stopped"] and stopped["transfers"] == []


def person(key, wallets, strength="weak"):
    return {"key": key, "kind": "user", "id": key, "title": f"P{key}", "username": f"p{key}", "strength": strength, "distance": 2,
            "reasons": [{"code": "gave", "count": 1, "months": 1}], "read": True, "gifts_total": 1, "wallets": wallets}


def connections():
    return {
        "source": {"key": 1, "kind": "user", "id": 1, "title": "Root", "username": "root", "wallets": [A]},
        "gifts": {"total": 1, "read": 1, "hidden": 0, "popular": False, "months": {}},
        "people": [person(2, [B]), person(3, [C]), person(4, [D]), person(5, [D])], "places": [], "others": [], "links": [], "circles": [], "paths": [],
        "coverage": {"profiles": 5, "unread": 0, "found": 4, "stopped": ""}, "collected_at": "2026-01-01T00:00:00+00:00"}


def test_transfers_strengthen_links_once():
    row = {"count": 1, "ton": 1.5, "first": "2024-01-01T00:00:00+00:00", "last": "2024-02-01T00:00:00+00:00"}
    asked = []

    def find(addresses, _cancelled):
        asked.append(addresses)
        return {"transfers": [{"from": A, "to": B, **row}, {"from": B, "to": A, **row}, {"from": A, "to": C, **row}, {"from": B, "to": C, **row}],
                "checked": addresses, "partial": [], "skipped": [], "stopped": False}

    original = connections()
    report = with_transfers(with_transfers(original, find=find), find=find)
    assert asked[0] == [A, B, C] and original["links"] == []
    strengths = {item["key"]: item["strength"] for item in report["people"]}
    assert strengths == {2: "strong", 3: "medium", 4: "weak", 5: "weak"} and len(report["links"]) == 4
    assert report["people"][0]["reasons"][-1] == {"code": "ton", "count": 2, "amount": 3.0} and report["ton_check"]["found"] == 3
    assert "TON transfer" in render_html(data_report("telegram", report)) and len(network_graph(report).edges) == 9
    assert network_view(report)["ton_check"]["checked"] == 3


def test_transfers_need_two_owners():
    report = connections()
    report["people"] = report["people"][2:]
    assert with_transfers(report, find=None)["ton_check"]["checked"] == 0


def telegram_gift():
    day = datetime(2024, 5, 1, tzinfo=UTC)
    gift = types.StarGiftUnique(
        id=1, gift_id=1, title="Star", slug="Star-7", num=7, availability_issued=9, availability_total=9, owner_id=types.PeerUser(2),
        owner_address=A, gift_address=B, attributes=[
            types.StarGiftAttributeModel("Gold", None, None),
            types.StarGiftAttributeOriginalDetails(types.PeerUser(3), day, types.PeerUser(4), types.TextWithEntities("for you", []))])
    users = [types.User(id=2, access_hash=1, first_name="Bob", username="bob"), types.User(id=3, access_hash=1, first_name="Ann")]

    async def client(request):
        assert request.slug == "Star-7"
        return SimpleNamespace(gift=gift, users=users, chats=[])

    return asyncio.run(collect_gift(client, parse_gift("https://t.me/nft/Star-7")))


def test_gift_from_telegram():
    gift = telegram_gift()
    assert gift["owner"]["username"] == "bob" and gift["first_owner"]["title"] == "Ann" and gift["first_sender"]["id"] == 4
    assert (gift["model"], gift["message"], gift["owner_wallet"], gift["item_address"]) == ("Gold", "for you", A, B)
    with pytest.raises(TelegramError):
        parse_gift("https://t.me/durov")


def test_tongue_uses_the_gift_and_survives_a_failure():
    identity, notes = GiftIdentity("star-7", "https://t.me/nft/star-7"), []
    engine = SimpleNamespace(scanner=SimpleNamespace(client=None), resolve_gift=lambda _target, public_profiles: identity)
    options = SimpleNamespace(gift_lookup=lambda _slug, _cancelled: telegram_gift(), public_profiles=True)
    gift = prepare_gift(engine, "star-7", options, lambda: False, notes.append)
    assert [item["address"] for item in identity.ton_address_candidates] == [A, B] and identity.public_profiles == ["bob"]
    report = {"graph": {"nodes": [{"id": "gift:star-7", "type": "gift"}], "edges": []}}
    add_telegram_gift(report, gift)
    assert {node["id"] for node in report["graph"]["nodes"]} == {"gift:star-7", "telegram_profile:bob", "telegram_profile:3", "telegram_profile:4",
                                                             f"wallet:{A}"}
    assert len(report["graph"]["edges"]) == 4 and report["summary"]["telegram_owner"] == "@bob (ID 2)"

    def failure(_slug, _cancelled):
        raise TelegramError("flood", seconds=5)

    options.gift_lookup = failure
    assert prepare_gift(engine, "star-7", options, lambda: False, notes.append) is None and "did not answer" in notes[-1]
    options.gift_lookup = None
    assert prepare_gift(engine, "star-7", options, lambda: False, notes.append) is None
