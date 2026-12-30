from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable
from concurrent.futures import CancelledError, Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telethon import errors
from telethon.sessions import StringSession
from telethon.tl import functions, types

from laitoxx.core.settings.paths import TELEGRAM_VAULT_FILE

from .client import Credentials, Device, make_client
from .errors import TelegramError
from .gift import collect_gift, parse_gift
from .messages import collect_messages
from .network import MAX_COMPARED, Collector, Options
from .photos import collect_photos
from .profile import collect_profile, kind_of, usernames, when
from .rpc_codes import CODES
from .session_file import read_session_file
from .targets import Target, parse_target
from .vault import Vault

PAUSE = 1.0


def _translate(error: Exception) -> Exception:
    if isinstance(error, errors.FloodError) and getattr(error, "seconds", None):
        return TelegramError("flood", seconds=error.seconds)
    code = next((code for kinds, code in CODES if isinstance(error, kinds)), None)
    if code:
        return TelegramError(code)
    if isinstance(error, errors.RPCError):
        return TelegramError("answer", detail=str(error)[:300])
    return TelegramError("network") if isinstance(error, (OSError, asyncio.TimeoutError)) else error


class TelegramWorker:
    def __init__(self, path: Path = TELEGRAM_VAULT_FILE, factory: Callable = make_client):
        self.vault, self._factory = Vault(path), factory
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="telegram-worker", daemon=True)
        self._thread.start()
        self._busy = threading.Lock()
        self._clients: dict[str, Any] = {}
        self._known: dict[tuple[Any, Target], Any] = {}
        self._login: tuple[Any, Credentials, str] | None = None
        self._last = 0.0
        self._current: Future | None = None

    def abort(self) -> None:
        if (current := self._current) is not None:
            current.cancel()

    def _search(self, work, cancelled: Callable[[], bool]) -> dict:
        # I pause between searches, because Telegram limits accounts that send requests in bursts.
        time.sleep(max(0.0, self._last + PAUSE - time.monotonic()))
        try:
            return self._run(work, cancelled)
        finally:
            self._last = time.monotonic()

    def _run(self, work, cancelled: Callable[[], bool] = lambda: False):
        with self._busy:
            future = self._current = asyncio.run_coroutine_threadsafe(work, self._loop)
            try:
                while True:
                    if cancelled():
                        future.cancel()
                    try:
                        return future.result(0.2)
                    except FutureTimeout:
                        if future.done():
                            raise
            except CancelledError as error:
                raise TelegramError("cancelled") from error
            except Exception as error:
                translated = _translate(error)
                if translated is error:
                    raise
                raise translated from error
            finally:
                self._current = None

    def close(self) -> None:
        if not self._loop.is_running():
            return
        self._run(self._disconnect())
        self.vault.lock()
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(5)

    def lock(self) -> None:
        self._run(self._disconnect())
        self.vault.lock()

    async def _disconnect(self, identifier: str = "") -> None:
        chosen = [identifier] if identifier else list(self._clients)
        for client in filter(None, [self._clients.pop(key, None) for key in chosen]):
            await client.disconnect()
            self._known = {key: entity for key, entity in self._known.items() if key[0] is not client}
        if self._login and not identifier:
            client, self._login = self._login[0], None
            await client.disconnect()

    def request_code(self, phone: str, credentials: Credentials) -> str:
        self.vault.accounts()
        target = parse_target("+" + phone.strip().lstrip("+"))
        return self._run(self._request_code(target.value, credentials))

    async def _request_code(self, phone: str, credentials: Credentials) -> str:
        await self._cancel_login()
        client = self._factory(StringSession(), credentials)
        try:
            await client.connect()
            sent = await client.send_code_request(phone)
        except BaseException:
            await client.disconnect()
            raise
        self._login = client, credentials, phone
        return type(sent.type).__name__.removeprefix("SentCodeType").casefold()

    def sign_in(self, code: str = "", password: str = "") -> dict | None:
        # I return nothing when the account also needs its cloud password.
        return self._run(self._sign_in(code, password))

    async def _sign_in(self, code: str, password: str) -> dict | None:
        if self._login is None:
            raise TelegramError("login_missing")
        client, credentials, phone = self._login
        try:
            if password:
                await client.sign_in(password=password)
            else:
                await client.sign_in(phone, code.strip())
        except errors.SessionPasswordNeededError:
            return None
        account = await self._remember(client, credentials, "login")
        self._login = None
        return account

    def cancel_login(self) -> None:
        self._run(self._cancel_login())

    async def _cancel_login(self) -> None:
        if self._login:
            client, self._login = self._login[0], None
            await client.disconnect()

    def import_session(self, path: str | Path, credentials: Credentials) -> dict:
        self.vault.accounts()
        session, kind = read_session_file(path)
        return self._run(self._import(session, credentials, kind))

    async def _import(self, session: StringSession, credentials: Credentials, kind: str) -> dict:
        client = self._factory(session, credentials)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                raise TelegramError("session_dead")
            return await self._remember(client, credentials, kind)
        except BaseException:
            await client.disconnect()
            raise

    async def _remember(self, client: Any, credentials: Credentials, source: str) -> dict:
        me = await client.get_me()
        if me.bot:
            raise TelegramError("bot_account")
        identifier, names = str(me.id), usernames(me)
        account = {
            "id": identifier, "name": " ".join(filter(None, (me.first_name, me.last_name))), "username": names[0] if names else "",
            "phone": f"+{me.phone}" if me.phone else "", "dc": client.session.dc_id, "api_id": credentials.api_id,
            "api_hash": credentials.api_hash, "device": asdict(credentials.device), "source": source,
            "added": when(datetime.now(UTC)), "session": client.session.save(),
        }
        self.vault.put(account)
        if previous := self._clients.pop(identifier, None):
            await previous.disconnect()
        self._clients[identifier] = client
        return next(item for item in self.vault.accounts() if item["id"] == identifier)

    def remove(self, identifier: str) -> None:
        self._run(self._disconnect(identifier))
        self.vault.remove(identifier)

    async def _client(self, identifier: str) -> Any:
        account = self.vault.account(identifier)
        client = self._clients.get(account["id"])
        if client is None:
            credentials = Credentials(account["api_id"], account["api_hash"], Device(**account["device"]))
            client = self._factory(StringSession(account["session"]), credentials)
        if not client.is_connected():
            await client.connect()
            if not await client.is_user_authorized():
                await client.disconnect()
                raise TelegramError("session_dead")
        self._clients[account["id"]] = client
        return client

    async def _resolve(self, client: Any, target: Target) -> Any:
        # I remember found profiles, because Telegram allows only a few searches by username in a row.
        key = client, Target(target.kind, target.value.casefold() if target.kind == "username" else target.value)
        if key not in self._known:
            entity = await self._find(client, target)
            if isinstance(entity, types.ChatInvite):
                return entity
            self._known[key] = entity
        return self._known[key]

    @staticmethod
    async def _find(client: Any, target: Target) -> Any:
        if target.kind == "phone":
            result = await client(functions.contacts.ResolvePhoneRequest(target.value))
            return next(user for user in result.users if user.id == result.peer.user_id)
        if target.kind == "invite":
            answer = await client(functions.messages.CheckChatInviteRequest(target.value))
            return answer if isinstance(answer, types.ChatInvite) else answer.chat
        if target.kind == "username":
            result = await client(functions.contacts.ResolveUsernameRequest(target.value))
            identifier = getattr(result.peer, "user_id", None) or getattr(result.peer, "channel_id", None)
            return next(item for item in (*result.users, *result.chats) if item.id == identifier)
        try:
            return await client.get_entity(int(target.value))
        except ValueError as error:
            raise TelegramError("id_unknown") from error

    def profile(self, target: str, account: str = "", cancelled: Callable[[], bool] = lambda: False) -> dict:
        parsed = parse_target(target)

        async def work() -> dict:
            client = await self._client(account)
            return {"target": target.strip(), **await collect_profile(client, await self._resolve(client, parsed))}

        return self._search(work(), cancelled)

    def messages(self, chat: str, query: str = "", author: str = "", limit: int = 50, account: str = "",
                 cancelled: Callable[[], bool] = lambda: False) -> dict:
        place, person = parse_target(chat), parse_target(author) if author.strip() else None

        async def work() -> dict:
            client = await self._client(account)
            entity = await self._resolve(client, place)
            writer = await self._resolve(client, person) if person else None
            if writer is not None and kind_of(entity) == "channel":
                raise TelegramError("author_channel")
            return await collect_messages(client, entity, query.strip(), writer, limit)

        return self._search(work(), cancelled)

    def network(self, target: str, compared: list[str] | None = None, depth: int = 2, profiles: int = 60, account: str = "",
                cancelled: Callable[[], bool] = lambda: False, progress: Callable[[int, int], None] = lambda _done, _limit: None,
                links: bool = True, pictures: bool = False) -> dict:
        source, others = parse_target(target), [parse_target(item) for item in compared or []]
        options = Options(depth, profiles, links, pictures)
        if len(others) > MAX_COMPARED:
            raise TelegramError("network_compared", count=MAX_COMPARED)

        async def work() -> dict:
            client = await self._client(account)
            entities = [await self._resolve(client, item) for item in (source, *others)]
            if not all(isinstance(item, (types.User, types.Channel)) for item in entities):
                raise TelegramError("closed")
            return await Collector(client, options, cancelled, progress).run(entities[0], entities[1:])

        # I pass the cancellation inside, so a stopped search still returns everything it has found.
        return self._search(work(), lambda: False)

    def photos(self, target: str, account: str = "", cancelled: Callable[[], bool] = lambda: False,
               progress: Callable[[int, int], None] = lambda _done, _limit: None, keep: bool = False) -> dict:
        parsed = parse_target(target)

        async def work() -> dict:
            client = await self._client(account)
            return await collect_photos(client, await self._resolve(client, parsed), cancelled, progress, keep)

        return self._search(work(), lambda: False)

    def gift(self, value: str, account: str = "", cancelled: Callable[[], bool] = lambda: False) -> dict:
        slug = parse_gift(value)

        async def work() -> dict:
            return await collect_gift(await self._client(account), slug)

        return self._search(work(), cancelled)
