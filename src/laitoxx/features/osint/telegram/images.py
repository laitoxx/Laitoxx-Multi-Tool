from __future__ import annotations

import asyncio
import base64
import io
from collections.abc import Callable, Iterable
from typing import Any

from PIL import Image, ImageOps
from telethon import errors, utils

AVATAR = 160
AVATARS = 200
PARALLEL = 4
TINT = 30
Mark = tuple[int, int, tuple[int, ...]]
MAX_PIXELS = 16_000_000


def shrink(data: bytes, size: int = AVATAR) -> str:
    # I encode every picture again, so a graph or a report never carries the original bytes of a stranger.
    try:
        with Image.open(io.BytesIO(data)) as source:
            if source.width * source.height > MAX_PIXELS:
                return ""
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((size, size))
            output = io.BytesIO()
            image.save(output, "JPEG", quality=82)
    except (OSError, ValueError, Image.DecompressionBombError):
        return ""
    return base64.b64encode(output.getvalue()).decode()


def fingerprint(image: Image.Image) -> Mark:
    gray = ImageOps.grayscale(image)
    rows = gray.resize((9, 8), Image.Resampling.LANCZOS).tobytes()
    steps = "".join("1" if rows[row * 9 + column] > rows[row * 9 + column + 1] else "0" for row in range(8) for column in range(8))
    small = gray.resize((8, 8), Image.Resampling.LANCZOS).tobytes()
    mean = sum(small) / 64
    # I add the colors of four quarters, because different pictures can have the same outline.
    colors = tuple(image.convert("RGB").resize((2, 2), Image.Resampling.BOX).tobytes())
    return int(steps, 2), int("".join("1" if value >= mean else "0" for value in small), 2), colors


def alike(first: Mark, second: Mark) -> bool:
    close = all(abs(left - right) <= TINT for left, right in zip(first[2], second[2], strict=True))
    return close and (first[0] ^ second[0]).bit_count() <= 5 and (first[1] ^ second[1]).bit_count() <= 5


def preview(entity: Any) -> str:
    stripped = getattr(getattr(entity, "photo", None), "stripped_thumb", None)
    return shrink(utils.stripped_photo_to_jpg(stripped)) if stripped else ""


async def collect_avatars(client: Any, entities: dict[int, Any], cancelled: Callable[[], bool]) -> dict[int, str]:
    # I use the tiny preview from the profile when the photo cannot be loaded, so a limit never breaks the search.
    gate, limited = asyncio.Semaphore(PARALLEL), asyncio.Event()

    async def load(key: int, entity: Any) -> tuple[int, str]:
        async with gate:
            data = None
            if getattr(entity.photo, "photo_id", None) and not limited.is_set() and not cancelled():
                try:
                    data = await client.download_profile_photo(entity, file=bytes, download_big=False)
                except errors.FloodWaitError:
                    limited.set()
                except (errors.RPCError, OSError, ValueError):
                    data = None
            return key, (shrink(data) if data else "") or preview(entity)

    chosen = [(key, entity) for key, entity in entities.items() if getattr(entity, "photo", None)][:AVATARS]
    return {key: picture for key, picture in await gather(load(key, entity) for key, entity in chosen) if picture}


async def gather(works: Iterable) -> list:
    # I stop the rest after a failure, so no request continues after the search has ended.
    tasks = [asyncio.ensure_future(work) for work in works]
    try:
        return await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
