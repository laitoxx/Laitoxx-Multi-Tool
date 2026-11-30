from __future__ import annotations

import re
import time

from .models import CheckResult

TELEGRAM_SITES = {"telegram", "telegram bot"}
_PLACEHOLDER_TITLE = re.compile(r"^Telegram: (Contact|Join Group Chat|View) @", re.I)
_PLACEHOLDER_IMAGE = "telegram.org/img/t_logo"


def is_telegram_site(name: str) -> bool:
    return name.casefold() in TELEGRAM_SITES


def check_telegram(result: CheckResult, username: str, *, bot: bool) -> CheckResult:
    from laitoxx.features.osint.tongue.telegram_discovery import discover_telegram, normalize_telegram_target

    result.engine = "telegram"
    try:
        normalize_telegram_target(username)
    except ValueError:
        result.status, result.error_message = "not_found", "Invalid format"
        return result
    if bot and not username.casefold().endswith("bot"):
        result.status, result.error_message = "not_found", "Invalid format"
        return result
    started = time.perf_counter()
    try:
        discovery = discover_telegram(username)
    except Exception as error:
        result.status, result.error_message = "error", str(error)[:200]
        return result
    result.response_time_ms = round((time.perf_counter() - started) * 1000, 1)
    profile = discovery.get("profile") or {}
    fetched = any(source.get("status") == "fetched" for source in discovery.get("sources") or [])
    if not fetched:
        result.status = "error"
        result.error_message = next((source.get("message") for source in discovery.get("sources") or [] if source.get("message")), "Telegram page unavailable")
        return result
    title = str(profile.get("title") or "")
    image = str(profile.get("image") or "")
    if not title or _PLACEHOLDER_TITLE.match(title) or (_PLACEHOLDER_IMAGE in image and not profile.get("description")):
        result.status, result.confidence = "not_found", 0.9
        result.evidence = ["t.me shows the empty contact page"]
        return result
    result.status, result.confidence = "confirmed", 0.95
    result.profile_url = str(profile.get("canonical") or profile.get("url") or result.url)
    result.observed_username = username
    result.display_name = title
    result.bio = str(profile.get("description") or "")
    if image and _PLACEHOLDER_IMAGE not in image:
        result.avatar_url = result.identity_avatar_url = image
    result.evidence = ["t.me public page with a profile name"]
    if profile.get("paketlib"):
        result.evidence.append("paketlib Telegram lookup")
    result.profile_evidence = [item for item in (f"name: {title}", f"bio: {result.bio[:160]}" if result.bio else "") if item]
    return result
