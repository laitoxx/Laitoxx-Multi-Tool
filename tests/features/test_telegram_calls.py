from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from telethon.extensions import BinaryReader
from telethon.tl import types

import laitoxx
from laitoxx.app.commands import commands
from laitoxx.app.reporting import data_report
from laitoxx.features.osint.telegram.call_clients import CLIENTS, identify
from laitoxx.features.osint.telegram.calls import watch_calls
from laitoxx.shared.reports import render_html

DAY = datetime(2026, 12, 30, 9, 46, 4, tzinfo=UTC)
DESKTOP = ["9.0.0", "8.0.0", "7.0.0", "13.0.0", "12.0.0", "11.0.0", "10.0.0"]
ANDROID = ["10.0.0", "11.0.0", "12.0.0", "13.0.0", "18.0.0", "19.0.0", "2.7.7", "5.0.0", "7.0.0", "8.0.0", "9.0.0"]


def requested(number, versions):
    protocol = types.PhoneCallProtocol(65, 92, versions, True, True)
    call = types.PhoneCallRequested(number, 1, DAY, 42, 7, b"1" * 32, protocol)
    return BinaryReader(bytes(types.UpdatePhoneCall(call))).tgread_object()


class Client:
    def __init__(self, updates=(), known=True, connected=True):
        self.updates, self.known, self.connected, self.receiving, self.handlers = updates, known, connected, [], []

    def add_event_handler(self, handler, _event):
        self.handlers.append(handler)

    def remove_event_handler(self, handler):
        self.handlers.remove(handler)

    async def set_receive_updates(self, value):
        self.receiving.append(value)
        for update in self.updates if value else ():
            await self.handlers[0](update)

    async def get_entity(self, peer):
        if not self.known:
            raise ValueError("unknown")
        return types.User(id=peer.user_id, first_name="Bob", username="bob")

    def is_connected(self):
        return self.connected


def watch(client, seconds=0.01, cancelled=lambda: False):
    seen = []
    return asyncio.run(watch_calls(client, seconds, cancelled, seen.append)), seen


def test_lists_from_real_calls_are_recognized():
    assert identify(DESKTOP) == {"match": "exact", "clients": [{"client": "desktop", "first": "7.5.0", "last": ""}]}
    assert identify(ANDROID) == {"match": "exact", "clients": [{"client": "android", "first": "12.10.4", "last": "13.3.1"}]}


@pytest.mark.parametrize("client", CLIENTS)
def test_every_row_of_the_table_finds_itself(client):
    found = identify(list(client.versions))
    assert found["match"] == "exact"
    assert {"client": client.name, "first": client.first, "last": client.last} in found["clients"]


def test_only_one_pair_of_clients_cannot_be_told_apart():
    pairs = {tuple(item["client"] for item in identify(list(row.versions))["clients"]) for row in CLIENTS}
    assert {pair for pair in pairs if len(pair) > 1} == {("ios", "desktop")}


def test_old_library_goes_last_only_on_ios():
    old = {row.name: row.versions.index("2.4.4") == len(row.versions) - 1 for row in CLIENTS if "2.4.4" in row.versions}
    assert old == {"android": False, "ios": True, "desktop": False}


def test_another_order_and_unknown_lists_are_marked():
    mixed = identify([*DESKTOP[1:], DESKTOP[0]])
    assert mixed["match"] == "set" and [item["client"] for item in mixed["clients"]] == ["android", "desktop"]
    assert identify(["99.0.0"]) == identify([]) == {"match": "unknown", "clients": []}


def test_watch_collects_incoming_calls_once():
    first, second = requested(1, DESKTOP), requested(2, ["99.0.0"])
    client = Client([first, first, types.UpdatePhoneCall(types.PhoneCallDiscarded(id=1)), second])
    report, seen = watch(client)
    assert [row["match"] for row in report["calls"]] == ["exact", "unknown"]
    assert [len(item["calls"]) for item in seen] == [1, 2]
    call = report["calls"][0]
    assert call["versions"] == DESKTOP and call["date"] == DAY.isoformat() and call["layers"] == [65, 92] and not call["video"]
    assert call["caller"] == {"kind": "user", "id": 42, "title": "Bob", "username": "bob"}
    assert report["stopped"] == "" and client.receiving == [True, False] and not client.handlers


def test_unknown_caller_keeps_the_id():
    report, _seen = watch(Client([requested(1, DESKTOP)], known=False))
    assert report["calls"][0]["caller"] == {"kind": "user", "id": 42, "title": "", "username": ""}


def test_cancel_and_lost_connection_keep_the_calls():
    for client, cancelled, reason in ((Client([requested(1, DESKTOP)]), lambda: True, "cancelled"),
                                      (Client([requested(1, DESKTOP)], connected=False), lambda: False, "network")):
        report, _seen = watch(client, 60, cancelled)
        assert report["stopped"] == reason and len(report["calls"]) == 1 and not client.handlers


def test_report_names_the_client():
    report, _seen = watch(Client([requested(1, ANDROID), requested(2, ["99.0.0"])]))
    html = render_html(data_report("telegram", report))
    assert "Telegram for Android 12.10.4 to 13.3.1" in html and "Unknown" in html and "@bob" in html
    assert render_html(data_report("telegram", watch(Client())[0]))


def test_interface_texts_exist_in_every_language():
    keys = {f"tg_client_{row.name}" for row in CLIENTS} | {f"tg_match_{name}" for name in ("exact", "set", "unknown")}
    for path in (Path(laitoxx.__file__).parent / "core/translations").glob("*.json"):
        assert keys <= set(json.loads(path.read_text(encoding="utf-8")))


def test_calls_are_not_available_to_assistants():
    assert not [name for name in commands() if "call" in name]
