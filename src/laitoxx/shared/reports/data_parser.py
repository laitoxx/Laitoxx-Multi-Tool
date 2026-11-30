from __future__ import annotations

import datetime as _dt
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

from .model import Block, Bullets, Chips, KeyValues, Section, Table, Text, normalize_tone

SKIP_KEYS = {"raw", "html", "body", "content_b64", "image_b64", "thumbnail_b64", "data_uri", "_raw", "raw_response"}
URL_KEYS = {"url", "link", "href", "profile_url", "final_url", "source_url", "avatar_url"}
TONE_KEYS = ("severity", "risk", "status", "state", "level", "confidence", "verdict")
_ACRONYMS = {"ip", "url", "dns", "tls", "ssl", "http", "id", "uuid", "asn", "mx", "ns", "txt", "cve", "cvss", "ton", "nft",
             "jwt", "mac", "ssid", "rdap", "whois", "cdn", "waf", "cms", "api", "csv", "json", "pdf", "isp", "gps", "exif"}


def humanize(key: Any) -> str:
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(key)).replace("_", " ").replace("-", " ").strip()
    words = [word.upper() if word.lower() in _ACRONYMS else word for word in text.split()]
    if not words:
        return str(key)
    first = words[0] if words[0].isupper() else words[0].capitalize()
    return " ".join([first, *words[1:]])


def scalar(value: Any, limit: int = 600) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (_dt.datetime, _dt.date)):
        return value.isoformat(sep=" ", timespec="minutes") if isinstance(value, _dt.datetime) else value.isoformat()
    if isinstance(value, Mapping):
        parts = [f"{humanize(k)}: {scalar(v, 120)}" for k, v in value.items() if is_scalar(v) and v not in (None, "", [], {})]
        text = "; ".join(parts[:8])
    elif isinstance(value, (list, tuple, set)):
        items = [scalar(item, 120) for item in list(value)[:20]]
        text = ", ".join(item for item in items if item)
        if len(value) > 20:
            text += f" (+{len(value) - 20} more)"
    else:
        text = str(value)
    return text if len(text) <= limit else text[:limit] + " ..."


def is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool, _dt.date))


def _blank(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def key_values(data: Mapping, title: str = "", skip: Iterable[str] = (), columns: int = 1) -> KeyValues:
    skipped = set(skip) | SKIP_KEYS
    rows = [(humanize(key), scalar(value)) for key, value in data.items()
            if key not in skipped and not _blank(value) and (is_scalar(value) or _flat(value))]
    return KeyValues(title=title, rows=rows, columns=columns if len(rows) > 6 else 1)


def _flat(value: Any) -> bool:
    if isinstance(value, (list, tuple)):
        return all(is_scalar(item) for item in value) and len(value) <= 12
    if isinstance(value, Mapping):
        return all(is_scalar(item) for item in value.values()) and len(value) <= 4
    return False


def table(rows: list[Mapping], title: str = "", columns: list[str] | None = None, limit: int = 400,
          max_columns: int = 7, tone_key: str | None = None) -> Table:
    rows = [row for row in rows if isinstance(row, Mapping)]
    if columns is None:
        counter: Counter = Counter()
        for row in rows[:200]:
            for key, value in row.items():
                if key not in SKIP_KEYS and not _blank(value) and (is_scalar(value) or _flat(value)):
                    counter[key] += 1
        ordered = [key for key, _count in counter.most_common()]
        columns = sorted(ordered[:max_columns], key=ordered.index)
    tone_key = tone_key or next((key for key in TONE_KEYS if any(key in row for row in rows[:50])), None)
    body = [[scalar(row.get(column), 300) for column in columns] for row in rows[:limit]]
    tones = [normalize_tone(row.get(tone_key)) if tone_key else "" for row in rows[:limit]]
    mono = tuple(i for i, column in enumerate(columns) if any(token in column.lower() for token in ("hash", "address", "ip", "uuid", "id", "port", "cidr")))
    links = tuple(i for i, column in enumerate(columns) if column.lower() in URL_KEYS or column.lower().endswith("_url"))
    note = f"Showing {limit} of {len(rows)} rows; the JSON export contains every row." if len(rows) > limit else ""
    return Table(title=title, columns=[humanize(column) for column in columns], rows=body,
                 tones=tones if any(tone not in ("", "neutral") for tone in tones) else [], mono=mono, links=links, note=note)


def blocks_for(value: Any, title: str = "", depth: int = 0) -> list[Block]:
    if _blank(value):
        return []
    if isinstance(value, Mapping):
        blocks: list[Block] = []
        flat = key_values(value, title)
        if flat.rows:
            blocks.append(flat)
        if depth >= 3:
            return blocks
        for key, item in value.items():
            if key in SKIP_KEYS or _blank(item) or is_scalar(item) or _flat(item):
                continue
            child = f"{title} / {humanize(key)}" if title else humanize(key)
            blocks.extend(blocks_for(item, child, depth + 1))
        return blocks
    if isinstance(value, (list, tuple)):
        if all(isinstance(item, Mapping) for item in value):
            return [table(list(value), title)]
        if all(is_scalar(item) for item in value):
            items = [scalar(item) for item in value if not _blank(item)]
            if items and max(len(item) for item in items) <= 32 and len(items) <= 60:
                return [Chips(title=title, items=[(item, "") for item in items])]
            return [Bullets(title=title, items=items)]
        return [Bullets(title=title, items=[scalar(item) for item in value])]
    text = scalar(value, 20000)
    return [Text(title=title, text=text, mono="\n" in text)]


def sections_for(data: Mapping, order: Iterable[str] = (), titles: Mapping[str, str] | None = None,
                 skip: Iterable[str] = ()) -> list[Section]:
    titles = titles or {}
    skipped = set(skip) | SKIP_KEYS
    keys = [key for key in order if key in data] + [key for key in data if key not in order]
    overview = Section("Overview")
    overview.add(key_values({key: data[key] for key in keys if key not in skipped}, columns=2))
    sections = [overview]
    for key in keys:
        value = data.get(key)
        if key in skipped or _blank(value) or is_scalar(value) or _flat(value):
            continue
        section = Section(titles.get(key, humanize(key)))
        for block in blocks_for(value):
            section.add(block)
        sections.append(section)
    return [section for section in sections if section.blocks]
