from __future__ import annotations

import base64
import json
import os
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .errors import TelegramError

MIN_PASSWORD = 8
MAX_FILE = 20_000_000
_COST = {"n": 2 ** 17, "r": 8, "p": 1}
_PUBLIC = ("id", "name", "username", "phone", "dc", "api_id", "device", "source", "added")


def _encode(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _derive(password: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, **_COST).derive(password.encode("utf-8"))


class Vault:
    # I keep all accounts in one encrypted file, so even their number stays unknown without the password.
    def __init__(self, path: Path):
        self.path = Path(path)
        self._key: bytes | None = None
        self._salt = b""
        self._accounts: dict[str, dict] = {}

    @property
    def exists(self) -> bool:
        return self.path.is_file()

    @property
    def unlocked(self) -> bool:
        return self._key is not None

    def create(self, password: str) -> None:
        if self.exists:
            raise TelegramError("vault_exists")
        if len(password) < MIN_PASSWORD:
            raise TelegramError("password_short", count=MIN_PASSWORD)
        self._salt = os.urandom(16)
        self._key, self._accounts = _derive(password, self._salt), {}
        self._save()

    def unlock(self, password: str) -> None:
        if not self.exists:
            raise TelegramError("vault_missing")
        try:
            if self.path.stat().st_size > MAX_FILE:
                raise ValueError
            stored = json.loads(self.path.read_text(encoding="utf-8"))
            # I accept only the parameters written here, so a replaced file cannot weaken the key or exhaust the memory.
            if stored["header"]["version"] != 1 or stored["header"]["cost"] != _COST:
                raise ValueError
            salt = base64.b64decode(stored["header"]["salt"], validate=True)
            nonce, data = (base64.b64decode(stored[name], validate=True) for name in ("nonce", "data"))
        except (ValueError, KeyError, TypeError) as error:
            raise TelegramError("vault_damaged") from error
        key = _derive(password, salt)
        try:
            plain = AESGCM(key).decrypt(nonce, data, self._header(salt)[1])
        except (InvalidTag, ValueError) as error:
            raise TelegramError("password_wrong") from error
        self._salt, self._key, self._accounts = salt, key, json.loads(plain)

    def lock(self) -> None:
        self._key, self._accounts = None, {}

    def delete(self) -> None:
        self.lock()
        self.path.unlink(missing_ok=True)

    def accounts(self) -> list[dict]:
        self._require()
        return [{key: account[key] for key in _PUBLIC} for account in self._accounts.values()]

    def account(self, identifier: str = "") -> dict:
        self._require()
        if not self._accounts:
            raise TelegramError("no_accounts")
        if not identifier:
            return next(iter(self._accounts.values()))
        if identifier not in self._accounts:
            raise TelegramError("account_unknown")
        return self._accounts[identifier]

    def put(self, account: dict) -> None:
        self._require()
        self._change({**self._accounts, str(account["id"]): account})

    def remove(self, identifier: str) -> None:
        self._require()
        self._change({key: value for key, value in self._accounts.items() if key != identifier})

    def _change(self, accounts: dict[str, dict]) -> None:
        previous, self._accounts = self._accounts, accounts
        try:
            self._save()
        except OSError:
            self._accounts = previous
            raise

    def _require(self) -> None:
        if not self.unlocked:
            raise TelegramError("vault_locked")

    @staticmethod
    def _header(salt: bytes) -> tuple[dict, bytes]:
        header = {"version": 1, "cost": _COST, "salt": _encode(salt)}
        return header, json.dumps(header, sort_keys=True).encode("ascii")

    def _save(self) -> None:
        header, bound = self._header(self._salt)
        nonce = os.urandom(12)
        data = AESGCM(self._key).encrypt(nonce, json.dumps(self._accounts).encode("utf-8"), bound)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # I replace the file in one step, so an interrupted write cannot destroy the saved accounts.
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=".vault-")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump({"header": header, "nonce": _encode(nonce), "data": _encode(data)}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
