from __future__ import annotations

import asyncio
import hashlib
import io
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any

from PIL import Image
from telethon import errors
from telethon.tl import functions, types

from .errors import TelegramError
from .images import MAX_PIXELS, PARALLEL, Mark, alike, fingerprint, gather
from .profile import brief, when

LIMIT = 300
PAGE = 100
BATCH = timedelta(minutes=10)
_GENERATED = (types.VideoSizeEmojiMarkup, types.VideoSizeStickerMarkup)


async def _of_user(client: Any, user: types.User) -> tuple[list[types.Photo], int, int | None]:
    full = (await client(functions.users.GetFullUserRequest(user))).full_user
    photos, total = [], 0
    while len(photos) < LIMIT:
        answer = await client(functions.photos.GetUserPhotosRequest(user, offset=len(photos), max_id=0, limit=PAGE))
        total = max(total, getattr(answer, "count", len(answer.photos)))
        photos += answer.photos
        if len(answer.photos) < PAGE or len(photos) >= total:
            break
    # I add the public photo: the owner shows it to people who are not allowed to see the main one.
    public = full.fallback_photo if isinstance(full.fallback_photo, types.Photo) else None
    found = {photo.id: photo for photo in (*photos, public) if isinstance(photo, types.Photo)}
    return list(found.values())[:LIMIT], max(total, len(found)), public.id if public else None


async def _photos(client: Any, entity: Any) -> tuple[list[types.Photo], int, int | None]:
    if isinstance(entity, types.User):
        return await _of_user(client, entity)
    if isinstance(entity, (types.Channel, types.Chat)):
        photos = [photo async for photo in client.iter_profile_photos(entity, limit=LIMIT) if isinstance(photo, types.Photo)]
        return photos, len(photos), None
    raise TelegramError("closed")


def _largest(photo: types.Photo) -> Any:
    # I choose a still picture, because Telethon returns a video for an animated photo.
    sizes = [size for size in photo.sizes if isinstance(size, (types.PhotoSize, types.PhotoSizeProgressive))]
    return max(sizes, key=lambda size: size.w * size.h, default=None)


def describe_photo(photo: types.Photo, data: bytes | None, public: int | None) -> tuple[dict, Mark | None]:
    size, moving = _largest(photo), photo.video_sizes or []
    generated = any(isinstance(item, _GENERATED) for item in moving)
    row = {"id": str(photo.id), "date": when(photo.date), "dc": photo.dc_id, "video": bool(moving) and not generated, "generated": generated,
           "public": photo.id == public, "stickers": bool(photo.has_stickers), "width": size.w if size else None,
           "height": size.h if size else None, "bytes": len(data or b""), "sha256": hashlib.sha256(data).hexdigest() if data else "", "same_as": []}
    if not data:
        return row, None
    try:
        with Image.open(io.BytesIO(data)) as image:
            return row, fingerprint(image) if image.width * image.height <= MAX_PIXELS else None
    except (OSError, ValueError, Image.DecompressionBombError):
        return row, None


def summarize(rows: list[dict], total: int) -> dict:
    dates = sorted(datetime.fromisoformat(row["date"]) for row in rows if row["date"])
    hours, days = Counter(date.hour for date in dates), Counter(date.weekday() for date in dates)
    gap = max(((later - earlier, earlier, later) for earlier, later in pairwise(dates)), default=None)
    batches: list[list[datetime]] = []
    for date in dates:
        if batches and date - batches[-1][-1] <= BATCH:
            batches[-1].append(date)
        else:
            batches.append([date])
    return {
        "total": total, "read": len(rows), "first": when(dates[0]) if dates else "", "last": when(dates[-1]) if dates else "",
        "years": dict(sorted(Counter(str(date.year) for date in dates).items())), "hours_utc": [hours[hour] for hour in range(24)],
        "weekdays": [days[day] for day in range(7)],
        "longest_gap": {"days": gap[0].days, "from": when(gap[1]), "to": when(gap[2])} if gap else None,
        "batches": [{"date": when(batch[0]), "count": len(batch)} for batch in batches if len(batch) > 1],
        "repeats": sum(bool(row["same_as"]) for row in rows), "videos": sum(row["video"] for row in rows),
    }


async def collect_photos(client: Any, entity: Any, cancelled: Callable[[], bool], progress: Callable[[int, int], None], keep: bool) -> dict:
    if isinstance(entity, types.ChatInvite):
        raise TelegramError("closed")
    photos, total, public = await _photos(client, entity)
    gate, limited, done = asyncio.Semaphore(PARALLEL), asyncio.Event(), Counter()

    async def load(photo: types.Photo) -> bytes | None:
        async with gate:
            size, data = _largest(photo), None
            if size is not None and not limited.is_set() and not cancelled():
                try:
                    data = await client.download_media(photo, file=bytes, thumb=size.type)
                except errors.FloodWaitError:
                    limited.set()
                except (errors.RPCError, OSError, ValueError):
                    data = None
            done["photos"] += 1
            progress(done["photos"], len(photos))
            return data

    pictures = await gather(load(photo) for photo in photos)
    described = [describe_photo(photo, data, public) for photo, data in zip(photos, pictures, strict=True)]
    described.sort(key=lambda item: item[0]["date"], reverse=True)
    for row, mark in described:
        row["same_as"] = [other["id"] for other, second in described if other is not row and mark and second and alike(mark, second)]
    rows = [row for row, _mark in described]
    report = {"owner": brief(entity), "photo_summary": summarize(rows, total), "photos": rows,
              "stopped": "cancelled" if cancelled() else "flood" if limited.is_set() else "", "collected_at": when(datetime.now(UTC))}
    if keep:
        report["pictures"] = {str(photo.id): data for photo, data in zip(photos, pictures, strict=True) if data}
    return report
