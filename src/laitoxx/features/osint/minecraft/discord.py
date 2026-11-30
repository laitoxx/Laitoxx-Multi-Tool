from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from .models import DiscordLink, Identity, MinecraftReport
from .transport import Transport

SNOWFLAKE = re.compile(r"(?<!\d)(\d{17,20})(?!\d)")
DISCORD_EPOCH_MS = 1420070400000


def snowflake_time(value: str) -> str:
    try:
        stamp = ((int(value) >> 22) + DISCORD_EPOCH_MS) / 1000
        return datetime.fromtimestamp(stamp, tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
    except (ValueError, OverflowError, OSError):
        return ""


def load_linked_accounts(path: str) -> dict[str, str]:
    # I accept DiscordSRV linkedaccounts.json ({discord_id: uuid}) and list exports of {discord, uuid} pairs.
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    pairs: dict[str, str] = {}
    if isinstance(data, dict):
        for key, value in data.items():
            if SNOWFLAKE.fullmatch(str(key)):
                pairs[str(key)] = str(value).replace("-", "").lower()
            elif SNOWFLAKE.fullmatch(str(value)):
                pairs[str(value)] = str(key).replace("-", "").lower()
    elif isinstance(data, list):
        for row in data:
            if isinstance(row, dict):
                discord = str(row.get("discord") or row.get("discord_id") or row.get("discordid") or "")
                uuid = str(row.get("uuid") or row.get("minecraft") or "")
                if SNOWFLAKE.fullmatch(discord) and uuid:
                    pairs[discord] = uuid.replace("-", "").lower()
    return pairs


def candidate_ids(identity: Identity, report: MinecraftReport) -> dict[str, str]:
    found: dict[str, str] = {}
    for key, value in identity.socials.items():
        if "discord" in key.lower():
            for match in SNOWFLAKE.findall(value):
                found[match] = f"Crafty social link ({key})"
    for hit in report.profiles:
        for name, value in hit.fields.items():
            if "discord" in name.lower():
                for match in SNOWFLAKE.findall(str(value)):
                    found[match] = f"{hit.site} profile field"
    return found


def resolve(transport: Transport, discord_id: str, source: str, confidence: str) -> DiscordLink:
    link = DiscordLink(discord_id, source, created_at=snowflake_time(discord_id), confidence=confidence)
    fetch = transport.get(f"https://japi.rest/discord/v1/user/{discord_id}", timeout=8)
    data = ((fetch.json() or {}).get("data") or {}) if fetch.ok else {}
    if isinstance(data, dict) and data:
        link.username = str(data.get("username") or "")
        link.global_name = str(data.get("global_name") or "")
        avatar = data.get("avatar")
        if avatar:
            link.avatar = f"https://cdn.discordapp.com/avatars/{discord_id}/{avatar}.png?size=128"
    return link


def scan_discord(transport: Transport, report: MinecraftReport, identity: Identity, linked_files: list[str]) -> None:
    candidates = {key: (source, "medium") for key, source in candidate_ids(identity, report).items()}
    target = identity.raw_uuid or identity.offline_uuid.replace("-", "")
    for path in linked_files:
        try:
            pairs = load_linked_accounts(path)
        except (OSError, ValueError) as error:
            report.status(f"DiscordSRV export ({Path(path).name})", "error", str(error))
            continue
        matches = [discord for discord, uuid in pairs.items() if uuid == target]
        report.status(f"DiscordSRV export ({Path(path).name})", "ok", f"{len(pairs)} links, {len(matches)} match")
        for discord in matches:
            candidates[discord] = (f"DiscordSRV link in {Path(path).name}", "high")
    for discord, (source, confidence) in list(candidates.items())[:20]:
        link = resolve(transport, discord, source, confidence)
        report.discord.append(link)
    if candidates:
        resolved = sum(1 for link in report.discord if link.username)
        report.status("japi.rest Discord lookup", "ok", f"{resolved}/{len(candidates)} resolved")
