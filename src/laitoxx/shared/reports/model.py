from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Any

TONES = ("neutral", "accent", "good", "info", "low", "medium", "high", "critical")


@dataclass
class Metric:
    label: str
    value: Any
    tone: str = "neutral"
    hint: str = ""


@dataclass
class Finding:
    severity: str
    text: str
    detail: str = ""


@dataclass
class Event:
    when: str
    label: str
    detail: str = ""
    tone: str = "neutral"


@dataclass
class Image:
    src: str
    caption: str = ""
    link: str = ""


@dataclass
class Block:
    title: str = ""


@dataclass
class KeyValues(Block):
    rows: list[tuple[str, Any]] = field(default_factory=list)
    columns: int = 1
    mono: bool = False


@dataclass
class Table(Block):
    columns: list[str] = field(default_factory=list)
    rows: list[list[Any]] = field(default_factory=list)
    tones: list[str] = field(default_factory=list)
    mono: tuple[int, ...] = ()
    links: tuple[int, ...] = ()
    note: str = ""


@dataclass
class Findings(Block):
    items: list[Finding] = field(default_factory=list)


@dataclass
class Chips(Block):
    items: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class Bullets(Block):
    items: list[str] = field(default_factory=list)
    ordered: bool = False
    mono: bool = False


@dataclass
class Text(Block):
    text: str = ""
    mono: bool = False


@dataclass
class Timeline(Block):
    events: list[Event] = field(default_factory=list)


@dataclass
class Gallery(Block):
    images: list[Image] = field(default_factory=list)


@dataclass
class Callout(Block):
    text: str = ""
    tone: str = "info"


@dataclass
class Bars(Block):
    items: list[tuple[str, float, str]] = field(default_factory=list)
    unit: str = ""


@dataclass
class Section:
    title: str
    blocks: list[Block] = field(default_factory=list)
    intro: str = ""
    icon: str = ""

    def add(self, block: Block | None) -> Section:
        if block is not None and not _empty(block):
            self.blocks.append(block)
        return self


@dataclass
class Report:
    kind: str
    title: str
    subject: str = ""
    subtitle: str = ""
    summary: str = ""
    metrics: list[Metric] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    meta: list[tuple[str, str]] = field(default_factory=list)
    hero_image: str = ""
    generated_at: _dt.datetime = field(default_factory=lambda: _dt.datetime.now().astimezone())
    notes: list[str] = field(default_factory=list)

    def section(self, title: str, intro: str = "", icon: str = "") -> Section:
        section = Section(title, intro=intro, icon=icon)
        self.sections.append(section)
        return section

    def prune(self) -> Report:
        self.sections = [section for section in self.sections if section.blocks or section.intro]
        return self


def _empty(block: Block) -> bool:
    if isinstance(block, KeyValues):
        return not any(value not in (None, "", [], {}, "-") for _key, value in block.rows)
    for name in ("rows", "items", "events", "images"):
        if hasattr(block, name):
            return not getattr(block, name)
    if isinstance(block, (Text, Callout)):
        return not block.text.strip()
    return False


def severity_rank(value: str) -> int:
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4, "good": 5, "accent": 6, "neutral": 7}
    return order.get(str(value).lower(), 8)


def normalize_tone(value: Any) -> str:
    text = str(value or "").strip().lower()
    aliases = {
        "crit": "critical", "severe": "critical", "fatal": "critical",
        "error": "high", "fail": "high", "failed": "high", "danger": "high", "vulnerable": "high", "bad": "high",
        "warn": "medium", "warning": "medium", "moderate": "medium", "suspicious": "medium",
        "minor": "low", "notice": "low",
        "ok": "good", "pass": "good", "passed": "good", "success": "good", "safe": "good", "found": "good", "valid": "good",
        "information": "info", "informational": "info", "unknown": "neutral", "none": "neutral",
    }
    text = aliases.get(text, text)
    return text if text in TONES else "neutral"
