from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from telethon import errors
from telethon.tl import functions, types

from laitoxx.app import telegram_access, telegram_commands
from laitoxx.app.commands import CommandError, commands
from laitoxx.app.reporting import data_report
from laitoxx.features.osint.telegram import service
from laitoxx.features.osint.telegram.client import Credentials, default_device
from laitoxx.features.osint.telegram.clues import clues
from laitoxx.features.osint.telegram.errors import TelegramError
from laitoxx.features.osint.telegram.service import TelegramWorker
from laitoxx.shared.reports import render_html

PASSWORD = "correct horse"
DAY = datetime(2024, 5, 1, 14, 30, tzinfo=UTC)
KEYS = Credentials(1, "a" * 32, default_device())
USER = types.User(
    id=42, access_hash=1, first_name="Bob", last_name="Lee", username="bob", premium=True, status=types.UserStatusOffline(was_online=DAY),
    usernames=[types.Username("bob", editable=True, active=True), types.Username("bobby", active=True), types.Username("old")])
GROUP = types.Channel(id=9, title="Public group", photo=types.ChatPhoto(photo_id=1, dc_id=4), date=DAY, megagroup=True, left=True, username="grp")
SECRET = types.Channel(id=10, title="Secret", photo=types.ChatPhotoEmpty(), date=DAY, megagroup=True)
PHOTO = types.Photo(id=5, access_hash=1, file_reference=b"", date=DAY, sizes=[], dc_id=2)


def full_user():
    return types.users.UserFull(
        full_user=types.UserFull(
            id=42, settings=types.PeerSettings(registration_month="03.2019", phone_country="GB"), notify_settings=types.PeerNotifySettings(),
            common_chats_count=1, about="Mail bob@example.com", birthday=types.Birthday(day=2, month=3), personal_channel_id=9),
        chats=[GROUP], users=[USER])


class FakeClient:
    def __init__(self, session, credentials):
        self.session, self.credentials = session, credentials
        self.connected, self.authorized, self.asked, self.failure = False, True, [], None
        session.set_dc(2, "149.154.167.51", 443)
        session.auth_key = service.StringSession().auth_key or SimpleNamespace(key=bytes(256))

    async def connect(self):
        self.connected = True

    async def disconnect(self):
        self.connected = False

    def is_connected(self):
        return self.connected

    async def is_user_authorized(self):
        return self.authorized

    async def send_code_request(self, phone):
        self.asked.append(phone)
        return SimpleNamespace(type=types.auth.SentCodeTypeApp(length=5))

    async def sign_in(self, phone=None, code=None, password=None):
        if password is None:
            if code != "12345":
                raise errors.PhoneCodeInvalidError(None)
            raise errors.SessionPasswordNeededError(None)
        if password != "cloud":
            raise errors.PasswordHashInvalidError(None)

    async def get_me(self):
        return types.User(id=7, first_name="Ann", username="ann", phone="10000000000")

    async def __call__(self, request):
        self.asked.append(type(request).__name__)
        if self.failure:
            raise self.failure
        if isinstance(request, functions.contacts.ResolveUsernameRequest):
            known = {"bob": USER, "grp": GROUP, "secret": SECRET}
            if request.username not in known:
                raise errors.UsernameNotOccupiedError(None)
            item = known[request.username]
            person = isinstance(item, types.User)
            return types.contacts.ResolvedPeer(
                peer=types.PeerUser(item.id) if person else types.PeerChannel(item.id), chats=[] if person else [item],
                users=[item] if person else [])
        if isinstance(request, functions.contacts.ResolvePhoneRequest):
            raise errors.PhoneNotOccupiedError(None)
        if isinstance(request, functions.users.GetFullUserRequest):
            return full_user()
        if isinstance(request, functions.photos.GetUserPhotosRequest):
            return types.photos.PhotosSlice(count=12, photos=[PHOTO], users=[])
        raise AssertionError(request)

    async def get_entity(self, _identifier):
        raise ValueError("unknown")

    async def iter_messages(self, chat, limit, search, from_user):
        self.asked.append((chat.id, limit, search, from_user and from_user.id))
        for number in range(3):
            yield SimpleMessage(number)


class SimpleMessage(types.Message):
    def __init__(self, number):
        super().__init__(id=number, peer_id=types.PeerChannel(9), date=DAY, message=f"hello {number} https://example.org/")

    sender, forward, file, reply_to_msg_id = USER, None, None, None


def make_worker(path) -> tuple[TelegramWorker, list]:
    clients = []

    def factory(session, credentials):
        clients.append(FakeClient(session, credentials))
        return clients[-1]

    worker = TelegramWorker(path / "vault.json", factory)
    return worker, clients


def add_account(worker) -> None:
    worker.vault.create(PASSWORD)
    worker.request_code("+1 000 000-00-00", KEYS)
    worker.sign_in(code="12345")
    worker.sign_in(password="cloud")


def code_of(call, *arguments) -> str:
    with pytest.raises(TelegramError) as caught:
        call(*arguments)
    return caught.value.code


def test_login_needs_a_password_first(tmp_path):
    worker, clients = make_worker(tmp_path)
    assert code_of(worker.request_code, "+10000000000", KEYS) == "vault_locked"
    assert code_of(worker.import_session, tmp_path / "a.session", KEYS) == "vault_locked" and not clients
    worker.vault.create(PASSWORD)
    assert code_of(worker.sign_in, "12345") == "login_missing"
    assert worker.request_code("+1 000 000-00-00", KEYS) == "app" and clients[0].asked == ["10000000000"]
    assert code_of(worker.sign_in, "1") == "code" and worker.sign_in(code="12345") is None
    assert code_of(worker.sign_in, "", "bad") == "cloud_password"
    account = worker.sign_in(password="cloud")
    assert account["id"] == "7" and account["dc"] == 2 and "session" not in account
    assert "cloud" not in str(worker.vault.account())
    worker.remove("7")
    assert worker.vault.accounts() == [] and not clients[0].connected
    worker.close()


def test_import_keeps_only_working_sessions(tmp_path, monkeypatch):
    worker, clients = make_worker(tmp_path)
    worker.vault.create(PASSWORD)
    monkeypatch.setattr(service, "read_session_file", lambda _path: (service.StringSession(), "pyrogram"))

    async def ended(_self):
        return False

    assert worker.import_session("a.session", KEYS)["source"] == "pyrogram"
    monkeypatch.setattr(FakeClient, "is_user_authorized", ended)
    assert code_of(worker.import_session, "a.session", KEYS) == "session_dead" and not clients[-1].connected
    worker.close()


def test_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PAUSE", 0)
    worker, clients = make_worker(tmp_path)
    add_account(worker)
    report = worker.profile("https://t.me/bob")
    details = report["details"]
    assert (report["id"], report["kind"], report["dc"], report["usernames"]) == (42, "user", 2, ["bob", "bobby"])
    assert details["registration_month"] == "03.2019" and details["birthday"] == "????-03-02" and details["photos_total"] == 12
    assert details["last_seen"] == "offline" and details["last_seen_at"] == "2024-05-01T14:30:00+00:00"
    assert report["linked"] == [{"kind": "group", "id": 9, "title": "Public group", "username": "grp"}] and report["flags"] == ["premium"]
    assert {(item.kind, item.value) for item in clues(report)} >= {("username", "bob"), ("username", "grp"), ("email", "bob@example.com")}
    assert "Bob Lee" in render_html(data_report("telegram", report))
    assert code_of(worker.profile, "@nobody1") == "not_found" and code_of(worker.profile, "123456") == "id_unknown"
    assert code_of(worker.profile, "+442079460958") == "phone_hidden"
    clients[0].failure = errors.FloodWaitError(None, 30)
    with pytest.raises(TelegramError) as caught:
        worker.profile("@bob")
    assert caught.value.code == "flood" and caught.value.values == {"seconds": 30}
    worker.close()


def test_messages_only_from_public_places(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PAUSE", 0)
    worker, clients = make_worker(tmp_path)
    add_account(worker)
    report = worker.messages("@grp", "hello", "@bob", 9000)
    assert clients[0].asked[-1] == (9, 500, "hello", 42)
    assert report["authors"][0]["messages"] == 3 and report["hours_utc"][14] == 3
    assert report["messages"][0]["link"] == "https://t.me/grp/0"
    assert "hello 1" in render_html(data_report("telegram", report))
    assert telegram_commands.messages_view(report)["messages"][0]["from"] == "bob"
    for private in ("@bob", "@secret"):
        assert code_of(worker.messages, private) == "not_public"
    assert code_of(worker.messages, "@grp", "", "", 5, "", lambda: True) == "cancelled"
    worker.close()


def test_commands_hide_secrets(tmp_path, monkeypatch):
    worker, _clients = make_worker(tmp_path)
    add_account(worker)
    worker.lock()
    asked = []
    monkeypatch.setattr(telegram_access, "_worker", worker)
    monkeypatch.setattr(telegram_access, "_ask", lambda: asked.append(1) or "")
    monkeypatch.setattr(telegram_access.os, "environ", {})
    command = commands()["telegram-accounts"]
    with pytest.raises(CommandError) as caught:
        command.run({}, lambda: False)
    assert "locked" in str(caught.value) and asked == [1]
    monkeypatch.setattr(telegram_access.os, "environ", {telegram_access.PASSWORD_VARIABLE: PASSWORD})
    assert command.run({}, lambda: False) == {"accounts": [{"id": "7", "name": "Ann", "username": "ann", "dc": 2}]}
    assert not any("password" in name for item in commands().values() for name in item.schema()["properties"] if "telegram" in item.name)
    worker.close()
