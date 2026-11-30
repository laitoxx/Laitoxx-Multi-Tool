from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PIL import Image

PHONE_WIDTHS = {540, 576, 640, 720, 750, 828, 1080, 1125, 1170, 1179, 1206, 1242, 1260, 1284, 1290, 1320, 1440, 1536, 1600}
NAME_HINTS = re.compile(r"(screenshot|screen_shot|скриншот|снимок экрана|ekran görüntüsü|captura|bildschirmfoto|截屏|スクリーンショット)", re.I)
CLOCK = re.compile(r"(?<![\d:])((?:上午|下午|午前|午後|오전|오후)\s?)?([01]?\d|2[0-3])\s?[:.]\s?([0-5]\d)(?![\d:])(\s?(?:AM|PM|am|pm))?")
BATTERY = re.compile(r"(?<!\d)(\d{1,3})\s?%")
NETWORK = re.compile(r"(?<![A-Za-z])(5G\+?|5GE|4G\+?|LTE\+?|3G|H\+|EDGE|VoLTE)(?![A-Za-z])")
MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|mär|mai|okt|dez|янв|фев|мар|апр|мая|май|июн|июл|авг|сен|окт|ноя|дек|січ|лют|бер|кві|тра|чер|лип|сер|вер|жов|лис|гру|oca|şub|nis|haz|tem|ağu|eyl|eki|kas|ara)[a-zа-яёіїєçğışöü]*\.?"
DATE = re.compile(r"(\d{4}[./-]\d{1,2}[./-]\d{1,2}|\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?|\d{1,2}\.?\s?" + MONTHS + r"|" + MONTHS + r"\s\d{1,2})", re.I)
CJK = re.compile(r"(?<=[\u3000-\u9fff\uac00-\ud7af])\s+(?=[\u3000-\u9fff\uac00-\ud7af])")
WEEKDAY = re.compile(r"(?<![\w-])(Mon|Tue|Wed|Thu|Fri|Sat|Sun|Mo|Di|Mi|Do|Fr|Sa|So|Пн|Вт|Ср|Чт|Пт|Сб|Вс|Pzt|Sal|Çar|Per|Cum|Cmt|Paz)(?:\.,?|,)(?=\s|$)", re.I)
NOISE_WORDS = {"am", "pm", "lte", "wifi", "kb", "kbs", "mb", "volte", "vo", "app", "store", "kb/s"}
HOMOGLYPHS = str.maketrans({"A": "А", "B": "В", "C": "С", "E": "Е", "H": "Н", "K": "К", "M": "М", "O": "О", "P": "Р", "T": "Т", "X": "Х", "Y": "У"})


def _flat_share(gray: np.ndarray) -> float:
    height, width = (gray.shape[0] // 8) * 8, (gray.shape[1] // 8) * 8
    if height < 8 or width < 8:
        return 0.0
    blocks = gray[:height, :width].reshape(height // 8, 8, width // 8, 8).swapaxes(1, 2).reshape(-1, 64)
    return float((blocks.std(axis=1) < 0.6).mean())


def _ink_mask(band: np.ndarray) -> np.ndarray:
    background = np.median(band, axis=1, keepdims=True)
    return np.abs(band - background) > 45


def statusbar_band(image: Image.Image) -> tuple[int, int] | None:
    width, height = image.size
    limit = max(24, int(min(height * 0.07, width * 0.16)))
    gray = np.asarray(image.convert("L").crop((0, 0, width, limit)), dtype=np.float32)
    rows = _ink_mask(gray).mean(axis=1) > 0.004
    start = next((index for index, value in enumerate(rows) if value), None)
    if start is None or start > limit * 0.6:
        return None
    end = start
    gap = 0
    for index in range(start, limit):
        if rows[index]:
            end, gap = index, 0
        else:
            gap += 1
            if gap > max(3, int(width * 0.006)) and end - start >= max(8, int(width * 0.012)):
                break
    if end - start < max(6, int(width * 0.008)):
        return None
    margin = max(4, (end - start) // 3)
    return max(0, start - margin), min(height, end + margin)


def _prepare(strip: Image.Image, target: int = 96) -> Image.Image:
    gray = np.asarray(strip.convert("L"), dtype=np.float32)
    background = np.median(gray)
    text = np.abs(gray - background)
    high = max(30.0, float(np.percentile(text, 99)))
    ink = np.clip(text / high, 0, 1)
    picture = Image.fromarray((255 - ink * 255).astype(np.uint8))
    scale = target / max(1, picture.height)
    picture = picture.resize((max(1, int(picture.width * scale)), target), Image.Resampling.LANCZOS)
    canvas = Image.new("L", (picture.width + 48, picture.height + 32), 255)
    canvas.paste(picture, (24, 16))
    return canvas


def _groups(strip: Image.Image) -> list[tuple[int, int]]:
    gray = np.asarray(strip.convert("L"), dtype=np.float32)
    columns = (np.abs(gray - np.median(gray)) > 45).any(axis=0)
    gap_limit = max(6, int(strip.height * 0.55))
    groups, start, gap = [], None, 0
    for index, value in enumerate(columns):
        if value:
            if start is None:
                start = index
            gap = 0
            end = index
        elif start is not None:
            gap += 1
            if gap > gap_limit:
                groups.append((start, end + 1))
                start, gap = None, 0
    if start is not None:
        groups.append((start, end + 1))
    return [(left, right) for left, right in groups if right - left >= strip.height * 0.3]


def parse_statusbar(text: str) -> dict:
    result = {"raw": text, "clock": "", "battery": None, "network": "", "date": "", "carrier": "", "twelve_hour": False}
    clock = CLOCK.search(text)
    rest = text
    if clock:
        prefix, hours, minutes, suffix = clock.groups()
        result["clock"] = f"{(prefix or '').strip()}{hours}:{minutes}{(' ' + suffix.strip().upper()) if suffix else ''}".strip()
        result["twelve_hour"] = bool(prefix or suffix)
        rest = rest.replace(clock.group(0), " ")
    levels = [match for match in BATTERY.finditer(rest) if 0 <= int(match.group(1)) <= 100]
    battery = levels[-1] if levels else None
    if battery:
        result["battery"] = int(battery.group(1))
        rest = rest.replace(battery.group(0), " ")
    network = NETWORK.search(rest)
    if network:
        result["network"] = network.group(1)
        rest = rest.replace(network.group(0), " ")
    weekday = WEEKDAY.search(rest)
    date = DATE.search(rest[weekday.end():] if weekday else rest)
    if weekday or (date and re.search(r"\d", date.group(0)) and re.search(r"[./-]|[A-Za-zА-Яа-я]", date.group(0))):
        pieces = [weekday.group(0) if weekday else "", date.group(0) if date else ""]
        result["date"] = " ".join(piece.strip(" ,") for piece in pieces if piece).strip()
        for piece in pieces:
            if piece:
                rest = rest.replace(piece, " ")
    result["carrier"] = guess_carrier(rest)
    return result


def guess_carrier(text: str) -> str:
    from .statusbar import carrier_countries

    words = [word.strip(".,:;'\"()[]|<>") for word in text.split()]
    words = [word for word in words if word and word.casefold() not in NOISE_WORDS]
    for exact in (True, False):
        for size in (1, 2, 3):
            for index in range(len(words) - size + 1):
                candidate = " ".join(words[index:index + size])
                for variant in carrier_variants(candidate):
                    known = _known(variant, exact) if len(variant) >= 2 and carrier_countries(variant) else ""
                    if known:
                        return variant if exact else known
    return ""


def _known(name: str, exact: bool) -> str:
    from .statusbar import CARRIERS

    text = " ".join(name.casefold().split())
    for items in CARRIERS.values():
        for item in items:
            if text == item if exact else (len(item) >= 4 and item in text):
                return item
    return ""


def _quality(text: str) -> tuple:
    return (bool(CLOCK.search(text)), bool(BATTERY.search(text)), bool(guess_carrier(text)), sum(character.isalnum() for character in text))


def carrier_variants(name: str) -> list[str]:
    variants = [name]
    cyrillic = name.translate(HOMOGLYPHS)
    if cyrillic != name:
        variants.append(cyrillic)
    return variants


def read_statusbar(image: Image.Image, languages) -> dict | None:
    from .ocr import CJK_LANGUAGES, read_text

    latin = [name for name in languages if name == "eng"] or list(languages)[:1]
    cyrillic = [name for name in languages if name in {"rus", "ukr", "bel", "bul", "srp"}]
    asian = [name for name in languages if name in CJK_LANGUAGES]

    band = statusbar_band(image)
    if band is None:
        return None
    strip = image.crop((0, band[0], image.width, band[1]))
    parts, extra = [], []
    for left, right in _groups(strip):
        crop = strip.crop((left, 0, right, strip.height))
        picture = _prepare(crop)
        piece = max((read_text(_prepare(crop, target), latin, psm=7) for target in (36, 96)), key=_quality)
        if piece:
            parts.append(piece)
        for group in (cyrillic, asian):
            if group:
                other = CJK.sub("", read_text(picture, group, psm=7))
                if other:
                    extra.append(other)
    parsed = parse_statusbar(" ".join(parts))
    if not parsed["carrier"]:
        parsed["carrier"] = guess_carrier(" ".join(extra))
    marker = re.search(r"(上午|下午|午前|午後|오전|오후)", " ".join(extra))
    if parsed["clock"] and marker and not parsed["twelve_hour"]:
        parsed["clock"] = f"{marker.group(1)}{parsed['clock']}"
        parsed["twelve_hour"] = True
    parsed["band"] = list(band)
    parsed["groups"] = parts
    parsed["extra"] = extra
    return parsed


def detect(image: Image.Image, *, path: str = "", exif: dict | None = None, fmt: str = "") -> dict:
    exif = exif or {}
    width, height = image.size
    short, long = min(width, height), max(width, height)
    reasons = []
    score = 0.0
    comment = str(exif.get("UserComment", "") or "")
    if "screenshot" in comment.casefold() or "screenshot" in str(exif.get("Software", "")).casefold():
        score += 3
        reasons.append("exif_screenshot")
    if NAME_HINTS.search(Path(path).name):
        score += 2
        reasons.append("file_name")
    camera = bool(exif.get("Make") or exif.get("Model") or exif.get("FNumber") or exif.get("ExposureTime"))
    if camera:
        score -= 2
        reasons.append("camera_exif")
    if short in PHONE_WIDTHS and long >= 1.6 * short:
        score += 1.5
        reasons.append("phone_resolution")
    if fmt.upper() == "PNG" and not camera:
        score += 1
        reasons.append("png")
    gray = np.asarray(image.convert("L").resize((max(8, width // 2), max(8, height // 2))), dtype=np.float32)
    flat = _flat_share(gray)
    if flat > 0.35:
        score += 1.5
        reasons.append("flat_ui")
    elif flat < 0.08:
        score -= 1
    band = statusbar_band(image) if long >= 1.6 * short else None
    if band is not None:
        score += 0.5
    return {"is_screenshot": score >= 3, "score": round(score, 2), "reasons": reasons, "flat_share": round(flat, 3),
            "has_statusbar_band": band is not None}
