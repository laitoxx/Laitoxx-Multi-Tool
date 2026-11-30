from __future__ import annotations

import base64
import hashlib
import json
import re
import uuid as uuid_module

from .models import Identity, MinecraftReport, NameChange, SkinRecord
from .transport import Transport

USERNAME = re.compile(r"^[A-Za-z0-9_]{1,16}$")
UUID = re.compile(r"^[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}$")
TEXTURE_URL = "https://textures.minecraft.net/texture/{}"


def normalize_query(value: str) -> tuple[str, str]:
    text = (value or "").strip()
    if UUID.fullmatch(text):
        return "uuid", dashed(text)
    if USERNAME.fullmatch(text):
        return "username", text
    raise ValueError("Enter a Java Edition nickname (up to 16 letters, digits or _) or a UUID")


def dashed(value: str) -> str:
    raw = value.replace("-", "").lower()
    return f"{raw[:8]}-{raw[8:12]}-{raw[12:16]}-{raw[16:20]}-{raw[20:]}" if len(raw) == 32 else value


def offline_uuid(username: str) -> str:
    # I reproduce UUID.nameUUIDFromBytes("OfflinePlayer:" + name), which offline-mode servers assign to cracked players.
    digest = bytearray(hashlib.md5(f"OfflinePlayer:{username}".encode()).digest())
    digest[6] = (digest[6] & 0x0F) | 0x30
    digest[8] = (digest[8] & 0x3F) | 0x80
    return str(uuid_module.UUID(bytes=bytes(digest)))


def _decode_textures(properties: list) -> dict:
    for item in properties or []:
        if item.get("name") == "textures":
            try:
                return json.loads(base64.b64decode(item.get("value", "") + "==").decode("utf-8")).get("textures", {})
            except (ValueError, UnicodeDecodeError):
                return {}
    return {}


def _apply_textures(identity: Identity, textures: dict) -> None:
    skin = textures.get("SKIN") or {}
    identity.skin_url = skin.get("url", "") or identity.skin_url
    identity.slim = (skin.get("metadata") or {}).get("model") == "slim"
    identity.cape_url = (textures.get("CAPE") or {}).get("url", "") or identity.cape_url


def _mojang(transport: Transport, report: MinecraftReport, kind: str, value: str) -> Identity | None:
    if kind == "username":
        lookup = transport.get(f"https://api.minecraftservices.com/minecraft/profile/lookup/name/{value}")
        report.status("Mojang profile lookup", lookup.state(), lookup.error, lookup.elapsed_ms)
        data = lookup.json() if lookup.ok else None
        if not isinstance(data, dict) or not data.get("id"):
            return None
        value = data["id"]
    session = transport.get(f"https://sessionserver.mojang.com/session/minecraft/profile/{value.replace('-', '')}?unsigned=false")
    report.status("Mojang session server", session.state(), session.error, session.elapsed_ms)
    data = session.json() if session.ok else None
    if not isinstance(data, dict) or not data.get("id"):
        return None
    identity = Identity(data.get("name", ""), dashed(data["id"]), premium=True, sources=["mojang"])
    _apply_textures(identity, _decode_textures(data.get("properties")))
    return identity


def _playerdb(transport: Transport, report: MinecraftReport, value: str) -> Identity | None:
    fetch = transport.get(f"https://playerdb.co/api/player/minecraft/{value}")
    report.status("PlayerDB", fetch.state(), fetch.error, fetch.elapsed_ms)
    player = ((fetch.json() or {}).get("data") or {}).get("player") if fetch.ok else None
    if not isinstance(player, dict) or not player.get("id"):
        return None
    identity = Identity(player.get("username", value), dashed(player["id"]), premium=True, sources=["playerdb"])
    identity.skin_url = player.get("skin_texture", "")
    _apply_textures(identity, _decode_textures(player.get("properties")))
    return identity


def _crafty(transport: Transport, report: MinecraftReport, identity: Identity) -> None:
    fetch = transport.get(f"https://crafty.gg/players/{identity.raw_uuid or identity.username}.json")
    report.status("Crafty", fetch.state(), fetch.error, fetch.elapsed_ms)
    data = fetch.json() if fetch.ok else None
    if not isinstance(data, dict):
        return
    identity.sources.append("crafty")
    names = sorted(data.get("usernames") or [], key=lambda item: str(item.get("changed_at") or ""), reverse=True)
    identity.history = [NameChange(item.get("username", ""), str(item.get("changed_at") or "")[:19])
                        for item in names if item.get("username") and not item.get("hidden")]
    identity.skins = [SkinRecord(item.get("hash", ""), TEXTURE_URL.format(item.get("hash", "")), bool(item.get("slim")),
                                 str(item.get("created_at") or "")[:19], "crafty")
                      for item in data.get("skins") or [] if item.get("hash")]
    identity.created_at = str(data.get("created_at") or "")[:19]
    identity.bio = str(data.get("bio") or "")[:600]
    location = data.get("location")
    identity.location = location.get("name", "") if isinstance(location, dict) else str(location or "")
    for social in data.get("socials") or []:
        if isinstance(social, dict) and (social.get("username") or social.get("url")):
            identity.socials[str(social.get("type") or social.get("platform") or "link")] = str(social.get("username") or social.get("url"))


def download_skin(transport: Transport, identity: Identity) -> bytes:
    if not identity.skin_url:
        return b""
    fetch = transport.get(identity.skin_url, limit=200_000)
    if fetch.ok and fetch.content[:8] == b"\x89PNG\r\n\x1a\n":
        identity.skin_sha256 = hashlib.sha256(fetch.content).hexdigest()
        return fetch.content
    return b""


def resolve_identity(transport: Transport, report: MinecraftReport, query: str) -> tuple[Identity, bytes]:
    kind, value = normalize_query(query)
    identity = _mojang(transport, report, kind, value) or _playerdb(transport, report, value)
    if identity is None:
        if kind == "uuid":
            raise LookupError("No Java Edition account uses this UUID")
        # I keep cracked-only nicknames investigable because offline-mode servers never consult Mojang.
        identity = Identity(value, premium=False, sources=["offline"])
    identity.offline_uuid = offline_uuid(identity.username)
    if identity.premium:
        _crafty(transport, report, identity)
    skin = download_skin(transport, identity)
    return identity, skin
