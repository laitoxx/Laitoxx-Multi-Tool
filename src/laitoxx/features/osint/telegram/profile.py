from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from telethon import utils
from telethon.tl import functions, types

from .errors import TelegramError

PHOTOS = 50
_FLAGS = ("verified", "premium", "scam", "fake", "restricted", "support", "deleted", "noforwards", "forum", "join_request")
_STATUS = {
    types.UserStatusOnline: "online", types.UserStatusOffline: "offline", types.UserStatusRecently: "recently",
    types.UserStatusLastWeek: "last_week", types.UserStatusLastMonth: "last_month",
}


def when(value: datetime | None) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds") if value else ""


def usernames(entity: Any) -> list[str]:
    names = [entity.username] if getattr(entity, "username", None) else []
    names += [item.username for item in getattr(entity, "usernames", None) or [] if item.active]
    return list(dict.fromkeys(names))


def kind_of(entity: Any) -> str:
    if isinstance(entity, types.User):
        return "bot" if entity.bot else "user"
    return "channel" if getattr(entity, "broadcast", False) else "group"


def brief(entity: Any) -> dict:
    names = usernames(entity)
    return {"kind": kind_of(entity), "id": entity.id, "title": utils.get_display_name(entity), "username": names[0] if names else ""}


def _photo_dc(photo: Any) -> int | None:
    return getattr(photo, "dc_id", None)


def _base(entity: Any, about: str) -> dict:
    names = usernames(entity)
    flags = [name for name in _FLAGS if getattr(entity, name, None)]
    return {
        **brief(entity), "usernames": names, "link": f"https://t.me/{names[0]}" if names else "", "dc": _photo_dc(entity.photo),
        "about": about or "", "flags": flags, "details": {}, "photos": [], "linked": [],
        "collected_at": when(datetime.now(UTC)),
    }


def _birthday(value: Any) -> str:
    if value is None:
        return ""
    return f"{value.year or '????'}-{value.month:02d}-{value.day:02d}"


def _commands(info: Any) -> list[str]:
    return [f"/{item.command}: {item.description}" for item in getattr(info, "commands", None) or []]


def describe_user(user: types.User, result: Any, photos: list, total: int) -> dict:
    full, settings = result.full_user, result.full_user.settings
    report = _base(user, full.about)
    status, location, hours = user.status, full.business_location, full.business_work_hours
    point = getattr(location, "geo_point", None)
    report["details"] = {
        "first_name": user.first_name, "last_name": user.last_name, "phone": f"+{user.phone.lstrip('+')}" if user.phone else "",
        "last_seen": _STATUS.get(type(status), "hidden"), "last_seen_at": when(getattr(status, "was_online", None)),
        "registration_month": getattr(settings, "registration_month", None), "phone_country": getattr(settings, "phone_country", None),
        "name_changed": when(getattr(settings, "name_change_date", None)), "photo_changed": when(getattr(settings, "photo_change_date", None)),
        "birthday": _birthday(full.birthday), "language": user.lang_code, "common_chats": full.common_chats_count,
        "gifts": full.stargifts_count, "rating_level": getattr(full.stars_rating, "level", None),
        "address": getattr(location, "address", ""), "coordinates": f"{point.lat}, {point.long}" if hasattr(point, "lat") else "",
        "timezone": getattr(hours, "timezone_id", ""), "bot_users": user.bot_active_users,
        "bot_description": getattr(full.bot_info, "description", ""), "bot_commands": _commands(full.bot_info),
        "photos_total": total,
    }
    report["photos"] = [{"date": when(item.date), "dc": item.dc_id, "video": bool(item.video_sizes)}
                        for item in photos if isinstance(item, types.Photo)]
    if report["dc"] is None and report["photos"]:
        report["dc"] = report["photos"][0]["dc"]
    report["linked"] = [brief(chat) for chat in result.chats if chat.id == full.personal_channel_id]
    return report


def describe_chat(chat: Any, result: Any) -> dict:
    full = result.full_chat
    report = _base(chat, full.about)
    location = getattr(full, "location", None)
    point = getattr(location, "geo_point", None)
    report["details"] = {
        # I skip the date for a member, because Telegram then returns the day of joining instead of the creation.
        "created": when(chat.date) if getattr(chat, "left", None) else "",
        "members": getattr(full, "participants_count", None) or getattr(chat, "participants_count", None),
        "online": getattr(full, "online_count", None), "admins": getattr(full, "admins_count", None),
        "members_hidden": getattr(full, "participants_hidden", None), "boost_level": getattr(chat, "level", None),
        "gifts": getattr(full, "stargifts_count", None), "statistics_dc": getattr(full, "stats_dc", None),
        "address": getattr(location, "address", ""), "coordinates": f"{point.lat}, {point.long}" if hasattr(point, "lat") else "",
    }
    photo = getattr(full, "chat_photo", None)
    if isinstance(photo, types.Photo):
        report["photos"] = [{"date": when(photo.date), "dc": photo.dc_id, "video": bool(photo.video_sizes)}]
    report["linked"] = [brief(item) for item in result.chats if item.id == getattr(full, "linked_chat_id", None)]
    return report


def describe_invite(invite: types.ChatInvite) -> dict:
    kind = "channel" if invite.broadcast else "group"
    photo = invite.photo if isinstance(invite.photo, types.Photo) else None
    return {
        "kind": kind, "id": None, "title": invite.title, "username": "", "usernames": [], "link": "", "dc": _photo_dc(photo),
        "about": invite.about or "", "flags": [name for name in ("verified", "scam", "fake") if getattr(invite, name)]
        + (["join_request"] if invite.request_needed else []),
        "details": {"members": invite.participants_count},
        "photos": [{"date": when(photo.date), "dc": photo.dc_id, "video": bool(photo.video_sizes)}] if photo else [],
        "linked": [brief(user) for user in invite.participants or []], "collected_at": when(datetime.now(UTC)),
    }


async def collect_profile(client: Any, entity: Any) -> dict:
    if isinstance(entity, types.ChatInvite):
        return describe_invite(entity)
    if isinstance(entity, types.User):
        result = await client(functions.users.GetFullUserRequest(entity))
        photos = await client(functions.photos.GetUserPhotosRequest(entity, offset=0, max_id=0, limit=PHOTOS))
        return describe_user(entity, result, photos.photos, getattr(photos, "count", len(photos.photos)))
    if isinstance(entity, types.Channel):
        return describe_chat(entity, await client(functions.channels.GetFullChannelRequest(entity)))
    if isinstance(entity, types.Chat):
        return describe_chat(entity, await client(functions.messages.GetFullChatRequest(entity.id)))
    raise TelegramError("closed")
