from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing

import pytest

from laitoxx.features.osint.telegram import client as client_module
from laitoxx.features.osint.telegram import session_file
from laitoxx.features.osint.telegram.client import Credentials, Device, ManagedConnection, default_device, proxy_options
from laitoxx.features.osint.telegram.errors import TelegramError
from laitoxx.features.osint.telegram.targets import Target, parse_target
from laitoxx.features.osint.telegram.vault import Vault

PASSWORD = "correct horse"
KEY = bytes(range(256))
ACCOUNT = {
    "id": "7", "name": "Ann", "username": "ann", "phone": "+10000000000", "dc": 2, "api_id": 1, "api_hash": "a" * 32, "device": {},
    "source": "login", "added": "", "session": "secret-session"}


def code_of(call, *arguments) -> str:
    with pytest.raises(TelegramError) as caught:
        call(*arguments)
    return caught.value.code


def test_vault_encrypts_accounts(tmp_path):
    path = tmp_path / "telegram" / "vault.json"
    vault = Vault(path)
    assert code_of(vault.accounts) == "vault_locked" and code_of(vault.unlock, PASSWORD) == "vault_missing"
    assert code_of(vault.create, "short") == "password_short" and not path.exists()
    vault.create(PASSWORD)
    vault.put(ACCOUNT)
    content = path.read_text(encoding="utf-8")
    assert not any(secret in content for secret in ("Ann", "secret-session", "a" * 32, PASSWORD, "+10000000000"))
    assert [item.name for item in path.parent.iterdir()] == ["vault.json"]
    other = Vault(path)
    assert code_of(other.unlock, "wrong password") == "password_wrong" and not other.unlocked
    other.unlock(PASSWORD)
    assert other.account()["session"] == "secret-session"
    assert not {"session", "api_hash"} & set(other.accounts()[0])
    assert code_of(other.account, "8") == "account_unknown"
    other.remove("7")
    assert code_of(other.account) == "no_accounts" and code_of(other.create, PASSWORD) == "vault_exists"
    other.lock()
    assert code_of(other.put, ACCOUNT) == "vault_locked"


def test_vault_refuses_changed_files(tmp_path):
    path = tmp_path / "vault.json"
    Vault(path).create(PASSWORD)
    stored = json.loads(path.read_text(encoding="utf-8"))
    weak = json.loads(json.dumps(stored))
    weak["header"]["cost"]["n"] = 2
    for content, code in ((json.dumps(weak), "vault_damaged"), ("[]", "vault_damaged"), ("{", "vault_damaged"),
                          (json.dumps({**stored, "nonce": "AAAAAAAAAAAAAAAA"}), "password_wrong")):
        path.write_text(content, encoding="utf-8")
        assert code_of(Vault(path).unlock, PASSWORD) == code


def test_failed_write_keeps_accounts(tmp_path, monkeypatch):
    vault = Vault(tmp_path / "vault.json")
    vault.create(PASSWORD)
    vault.put(ACCOUNT)

    def broken(*_arguments):
        raise OSError("disk is full")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError):
        vault.remove("7")
    assert vault.account()["id"] == "7" and len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize("text", ["@durov", "durov", "https://t.me/durov", "t.me/s/durov/12", "durov.t.me", "tg://resolve?domain=durov"])
def test_usernames(text):
    assert parse_target(text) == Target("username", "durov")


def test_other_targets():
    invite = Target("invite", "AAAAAEabcdefghijk")
    assert parse_target("+44 20 7946-0958") == parse_target("t.me/+442079460958") == Target("phone", "442079460958")
    assert parse_target("https://t.me/+AAAAAEabcdefghijk") == parse_target("t.me/joinchat/AAAAAEabcdefghijk") == invite
    assert parse_target("tg://join?invite=AAAAAEabcdefghijk") == invite
    assert parse_target("-1001234567890") == Target("id", "-1001234567890")
    for bad in ("", "@", "https://example.com/durov", "t.me/c/123/4", "+12", "a b", "@ab", "t.me/", "http://["):
        with pytest.raises(ValueError):
            parse_target(bad)


def test_device_and_keys_are_required():
    device = default_device()
    assert all((device.device_model, device.system_version, device.app_version, device.lang_code, device.system_lang_code))
    assert code_of(Device, "PC", " ", "1.0", "en", "en-US") == "device_empty"
    for api_id, api_hash in ((0, "a" * 32), (1, "a" * 31), (1, "z" * 32)):
        assert code_of(Credentials, api_id, api_hash, device) == "api_keys"
    client = client_module.make_client(client_module.StringSession(), Credentials(1, "a" * 32, device))
    request = client._init_request
    assert (request.device_model, request.system_version, request.app_version) == (
        device.device_model, device.system_version, device.app_version)


def test_connection_follows_proxy_rules(monkeypatch):
    import asyncio

    seen = []

    async def connect(self, timeout=None, ssl=None):
        seen.append(self._proxy)

    monkeypatch.setattr(client_module.ConnectionTcpFull, "_connect", connect)
    monkeypatch.setattr(client_module.NetworkManager, "proxy_url", staticmethod(lambda: "socks5h://us%40er:p%3Aw@127.0.0.1:9050"))
    for through_proxy in (True, False):
        monkeypatch.setattr(client_module, "route", lambda url, through=through_proxy: client_module_route(url, through))

        async def run():
            await ManagedConnection("149.154.167.51", 443, 2, loggers={"telethon.network.connection.connection": None})._connect()

        asyncio.run(run())
    assert seen[1] is None and seen[0] == {
        "proxy_type": "socks5", "addr": "127.0.0.1", "port": 9050, "rdns": True, "username": "us@er", "password": "p:w"}
    monkeypatch.setattr(client_module.NetworkManager, "proxy_url", staticmethod(lambda: "https://127.0.0.1:1"))
    assert code_of(proxy_options) == "proxy_type"


def client_module_route(url: str, through: bool):
    from types import SimpleNamespace

    assert url == "https://149.154.167.51"
    return SimpleNamespace(proxy=through, addresses=())


def make_session(path, kind: str, version: int):
    scripts = {
        "telethon": "CREATE TABLE version (version INTEGER PRIMARY KEY); CREATE TABLE sessions (dc_id INTEGER PRIMARY KEY, server_address TEXT,"
                    " port INTEGER, auth_key BLOB, takeout_id INTEGER{extra}); CREATE TABLE entities (id INTEGER PRIMARY KEY, hash INTEGER"
                    " NOT NULL, username TEXT, phone INTEGER, name TEXT, date INTEGER); CREATE TABLE sent_files (md5_digest BLOB, file_size"
                    " INTEGER, type INTEGER, id INTEGER, hash INTEGER, PRIMARY KEY(md5_digest, file_size, type)); CREATE TABLE update_state"
                    " (id INTEGER PRIMARY KEY, pts INTEGER, qts INTEGER, date INTEGER, seq INTEGER);",
        "pyrogram": "CREATE TABLE version (number INTEGER PRIMARY KEY); CREATE TABLE sessions (dc_id INTEGER PRIMARY KEY, api_id INTEGER,"
                    " test_mode INTEGER, auth_key BLOB, date INTEGER NOT NULL, user_id INTEGER, is_bot INTEGER);",
        "grammers": "CREATE TABLE dc_home (dc_id INTEGER NOT NULL, PRIMARY KEY(dc_id)); CREATE TABLE dc_option (dc_id INTEGER NOT NULL,"
                    " ipv4 TEXT NOT NULL, ipv6 TEXT NOT NULL, auth_key BLOB, PRIMARY KEY (dc_id));",
    }
    extra = ", tmp_auth_key BLOB" if version >= 8 else ""
    with closing(sqlite3.connect(path)) as database:
        database.executescript(scripts[kind].replace("{extra}", extra))
        if kind == "telethon":
            marks = "NULL, NULL" if version >= 8 else "NULL"
            database.execute(f"INSERT INTO sessions VALUES (4, '149.154.167.91', 443, ?, {marks})", [KEY])
        elif kind == "pyrogram":
            database.execute("INSERT INTO sessions VALUES (4, 1, 0, ?, 0, 7, 0)", [KEY])
        else:
            database.execute("INSERT INTO dc_home VALUES (4)")
            database.execute("INSERT INTO dc_option VALUES (4, '149.154.167.91:443', '[::1]:443', ?)", [KEY])
            database.execute(f"PRAGMA user_version = {version}")
        if kind != "grammers":
            database.execute("INSERT INTO version VALUES (?)", [version])
        database.commit()
    return path


@pytest.mark.parametrize("case", ["telethon 7", "telethon 8", "pyrogram 3", "pyrogram 4", "grammers 1"])
def test_import_with_real_converter(case, tmp_path):
    if session_file.find_converter() is None:
        pytest.skip("grammpars is not installed")
    kind, version = case.split()
    path = make_session(tmp_path / "a.session", kind, int(version))
    before = path.read_bytes()
    session, detected = session_file.read_session_file(path)
    assert detected == kind and session.dc_id == 4 and session.auth_key.key == KEY
    assert path.read_bytes() == before and len(list(tmp_path.iterdir())) == 1


def test_import_problems(tmp_path, monkeypatch):
    monkeypatch.setattr(session_file, "find_converter", lambda: None)
    assert code_of(session_file.read_session_file, tmp_path / "a.session") == "converter_missing"
    monkeypatch.setattr(session_file, "find_converter", lambda: tmp_path / "grammpars")
    (tmp_path / "text.session").write_text("not a database" * 100, encoding="utf-8")
    with closing(sqlite3.connect(tmp_path / "other.session")) as database:
        database.execute("CREATE TABLE notes (id INTEGER)")
    for name in ("missing", "text", "other"):
        assert code_of(session_file.read_session_file, tmp_path / f"{name}.session") == "session_file"
    assert not (tmp_path / "missing.session").exists()


def test_old_telethon_schema_is_updated_before_conversion(tmp_path, monkeypatch):
    seen = []

    def convert(_converter, source, _target, kind):
        seen.append((kind, session_file.detect_format(source)))
        raise TelegramError("session_convert", detail="stop")

    monkeypatch.setattr(session_file, "find_converter", lambda: tmp_path / "grammpars")
    monkeypatch.setattr(session_file, "_convert", convert)
    path = make_session(tmp_path / "a.session", "telethon", 7)
    assert code_of(session_file.read_session_file, path) == "session_convert"
    assert seen == [("telethon", ("telethon", 8))] and session_file.detect_format(path) == ("telethon", 7)
