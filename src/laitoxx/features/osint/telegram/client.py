from __future__ import annotations

import asyncio
import locale
import platform
from dataclasses import asdict, dataclass
from urllib.parse import unquote, urlsplit

from telethon import TelegramClient
from telethon.network import ConnectionTcpFull
from telethon.sessions import StringSession

from laitoxx import __version__
from laitoxx.core.settings.network_context import connection_scope
from laitoxx.core.settings.network_manager import NetworkManager, route

from .errors import TelegramError


@dataclass(frozen=True)
class Device:
    device_model: str
    system_version: str
    app_version: str
    lang_code: str
    system_lang_code: str

    def __post_init__(self) -> None:
        # I refuse empty values, because Telegram treats clients without a description as suspicious and blocks accounts.
        if not all(isinstance(value, str) and value.strip() for value in asdict(self).values()):
            raise TelegramError("device_empty")


def default_device() -> Device:
    language = (locale.getlocale()[0] or "en_US").replace("_", "-")
    if not (2 <= len(language) <= 6 and language.isascii()):
        language = "en-US"
    system = platform.system() or "Unknown"
    release = platform.mac_ver()[0] if system == "Darwin" else platform.release()
    return Device(
        device_model=f"PC {platform.machine() or '64bit'}", system_version=f"{'macOS' if system == 'Darwin' else system} {release}".strip(),
        app_version=f"Laitoxx {__version__}", lang_code=language.split("-")[0], system_lang_code=language)


@dataclass(frozen=True)
class Credentials:
    api_id: int
    api_hash: str
    device: Device

    def __post_init__(self) -> None:
        digits = self.api_hash.casefold()
        if not 0 < self.api_id < 2 ** 31 or len(digits) != 32 or set(digits) - set("0123456789abcdef"):
            raise TelegramError("api_keys")


def proxy_options() -> dict:
    parts = urlsplit(NetworkManager.proxy_url())
    kind = {"socks5h": "socks5", "socks5": "socks5", "http": "http"}.get(parts.scheme)
    if kind is None:
        raise TelegramError("proxy_type")
    return {"proxy_type": kind, "addr": parts.hostname, "port": parts.port, "rdns": True,
            "username": unquote(parts.username) if parts.username else None,
            "password": unquote(parts.password) if parts.password else None}


class ManagedConnection(ConnectionTcpFull):
    async def _connect(self, timeout=None, ssl=None):
        # I choose the route for every server, because Telegram can move a client to another data center.
        selected = await asyncio.to_thread(route, f"https://{self._ip}")
        self._proxy = proxy_options() if selected.proxy else None
        with connection_scope(self._ip, (self._ip,), direct=not selected.proxy):
            await super()._connect(timeout=timeout, ssl=ssl)


def make_client(session: StringSession, credentials: Credentials) -> TelegramClient:
    if NetworkManager.is_active():
        proxy_options()
    return TelegramClient(
        session, credentials.api_id, credentials.api_hash, connection=ManagedConnection, timeout=15, request_retries=2,
        connection_retries=2, flood_sleep_threshold=0, receive_updates=False, **asdict(credentials.device))
