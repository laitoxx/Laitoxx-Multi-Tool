from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from .auto_checks import finding

FILE_TIME = re.compile(r"(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})[ _T-]*(?:at |в |à |um )?(\d{2})[-_.:h]?(\d{2})(?:[-_.:m]?(\d{2}))?")
OCR_LANGUAGES = ("eng", "rus", "ukr", "chi_tra", "chi_sim", "jpn", "kor")


def file_name_time(path: str) -> datetime | None:
    match = FILE_TIME.search(Path(path).stem)
    if not match:
        return None
    parts = [int(part) if part else 0 for part in match.groups()]
    try:
        return datetime(*parts)
    except ValueError:
        return None


def _minutes(clock: str) -> int | None:
    match = re.search(r"(\d{1,2}):(\d{2})", clock)
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    afternoon = bool(re.search(r"PM|下午|午後|오후", clock))
    morning = bool(re.search(r"AM|上午|午前|오전", clock))
    if afternoon and hours < 12:
        hours += 12
    if morning and hours == 12:
        hours = 0
    return hours * 60 + minutes


def screen_findings(screen: dict, statusbar: dict | None, local: datetime | None) -> list[dict]:
    output = [finding("info", "af_screenshot", reasons=", ".join(screen["reasons"]))]
    if not statusbar:
        output.append(finding("info", "af_status_missing"))
        return output
    if statusbar.get("clock"):
        output.append(finding("info", "af_status_clock", value=statusbar["clock"]))
        shown = _minutes(statusbar["clock"])
        if local is not None and shown is not None:
            actual = local.hour * 60 + local.minute
            candidates = [shown]
            if not statusbar.get("twelve_hour") and shown < 13 * 60:
                candidates.append((shown + 720) % 1440)
            difference = min(min(abs(value - actual), 1440 - abs(value - actual)) for value in candidates)
            if difference <= 2:
                output.append(finding("ok", "af_status_clock_match", value=local.strftime("%H:%M")))
            else:
                output.append(finding("warn", "af_status_clock_mismatch", shown=statusbar["clock"], file=local.strftime("%H:%M")))
    if statusbar.get("date"):
        output.append(finding("info", "af_status_date", value=statusbar["date"]))
    if statusbar.get("carrier"):
        output.append(finding("info", "af_status_carrier", value=statusbar["carrier"]))
    if statusbar.get("battery") is not None:
        output.append(finding("info", "af_status_battery", value=statusbar["battery"]))
    countries = (statusbar.get("countries") or {}).get("ranked") or []
    if countries:
        output.append(finding("info", "af_status_country", codes=", ".join(item["country"] for item in countries[:3])))
    return output


def analyze_screen(picture, context: dict, path: str, *, network: bool) -> dict:
    from .ocr import OcrUnavailable, ensure_languages
    from .screenshot import detect, read_statusbar
    from .statusbar import infer

    screen = detect(picture, path=path, exif=context.get("exif"), fmt=context.get("format", ""))
    if not screen["is_screenshot"]:
        return {"screen": screen, "statusbar": None, "local": None, "findings": []}
    local = context.get("datetime")
    if local is not None:
        local = datetime.strptime(context["datetime_text"][:19].replace("-", ":"), "%Y:%m:%d %H:%M:%S")
    local = local or file_name_time(path)
    statusbar = None
    issue = ""
    try:
        languages = ensure_languages(OCR_LANGUAGES, download=network)
        statusbar = read_statusbar(picture, languages) if languages else None
    except (OcrUnavailable, OSError) as error:
        issue = str(error)[:200]
    if statusbar:
        statusbar["countries"] = infer(statusbar.get("carrier", ""), statusbar.get("clock", ""), statusbar.get("date", ""),
                                       " ".join(statusbar.get("groups", [])))
    findings = screen_findings(screen, statusbar, local)
    if issue:
        findings.append(finding("warn", "af_ocr_failed", message=issue))
    return {"screen": screen, "statusbar": statusbar, "local": local.isoformat() if local else None, "findings": findings}


def star_findings(stars: dict) -> list[dict]:
    if stars.get("has_stars"):
        return [finding("ok", "af_stars", count=stars["count"])]
    if stars.get("maybe"):
        return [finding("info", "af_maybe_stars", count=stars["count"])]
    return []
