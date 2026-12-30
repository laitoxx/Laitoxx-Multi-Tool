from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from telethon import errors, events
from telethon.tl import types

from .call_clients import identify
from .profile import brief, when

MAX_MINUTES = 180
_STEP = 0.3


async def _caller(client: Any, identifier: int) -> dict:
    try:
        return brief(await client.get_entity(types.PeerUser(identifier)))
    except (ValueError, errors.RPCError):
        return {"kind": "user", "id": identifier, "title": "", "username": ""}


async def watch_calls(client: Any, seconds: float, cancelled: Callable[[], bool], found: Callable[[dict], None]) -> dict:
    # I only listen: I never answer, decline or confirm a call, so the caller sees nothing from this program.
    loop, rows, started, stopped = asyncio.get_running_loop(), {}, datetime.now(UTC), ""

    def report() -> dict:
        return {"calls": [dict(row) for row in rows.values()], "started": when(started), "stopped": stopped,
                "collected_at": when(datetime.now(UTC))}

    async def received(update: Any) -> None:
        call = update.phone_call
        if not isinstance(call, types.PhoneCallRequested) or call.id in rows:
            return
        protocol, versions = call.protocol, list(call.protocol.library_versions)
        rows[call.id] = {
            "date": when(call.date), "video": bool(call.video), "versions": versions, "layers": [protocol.min_layer, protocol.max_layer],
            "caller": {"kind": "user", "id": call.admin_id, "title": "", "username": ""}, **identify(versions)}
        rows[call.id]["caller"] = await _caller(client, call.admin_id)
        found(report())

    client.add_event_handler(received, events.Raw(types.UpdatePhoneCall))
    try:
        await client.set_receive_updates(True)
        end = loop.time() + seconds
        while loop.time() < end:
            if cancelled():
                stopped = "cancelled"
                break
            if not client.is_connected():
                stopped = "network"
                break
            await asyncio.sleep(min(_STEP, max(0.0, end - loop.time())))
    finally:
        client.remove_event_handler(received)
        await client.set_receive_updates(False)
    return report()
