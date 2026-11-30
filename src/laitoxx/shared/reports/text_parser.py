from __future__ import annotations

import re
from dataclasses import dataclass, field

from .model import Bullets, Finding, Findings, KeyValues, Section, Table, Text

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_BOX_HEADER = re.compile(r"^\s*[┌├└]?─*\[\s*(.+?)\s*\][─\-=\s]*$")
_BRACKET_HEADER = re.compile(r"^\s*\[\s+(.+?)\s+\][\-=─]{3,}\s*$")
_RULE_HEADER = re.compile(r"^\s*(?:={3,}|-{3,}|#{2,})\s*(.+?)\s*(?:={3,}|-{3,}|#{2,})?\s*$")
_COUNT_HEADER = re.compile(r"^([A-Z][\w .&/'()-]{1,60}?)\s*\((\d+)\)\s*:?\s*$")
_COLON_HEADER = re.compile(r"^([A-Z][\w .&/'()-]{1,60}?):\s*$")
_SEPARATOR = re.compile(r"^[\s─-╿=\-_*.~]+$")
_STATUS = re.compile(r"^\s*\[\s*(OK|\+|-|!|\*|x|X|i|\?|ERROR|ERR|WARN|WARNING|INFO|FAIL|FAILED|PASS|VULN|HIGH|MEDIUM|LOW|CRITICAL|FOUND|MISS|SKIP)\s*\]\s*(.+)$")
_TAGGED = re.compile(r"^\s*\[([A-Z][A-Z0-9 _/-]{1,18})\]\s+(.+)$")
_NUMBERED = re.compile(r"^\s*\[\s*(\d+)\s*\]\s+(.+)$")
_KV = re.compile(r"^\s*(?:[-*•]\s+)?([A-Za-z][\w .()/#'&+-]{0,44}?)\s*(?::\s+|\s{2,}|\t+)(\S.*)$")
_COMPLETION = re.compile(r"\b(complete|completed|finished|done)\.?\s*$", re.IGNORECASE)
_TITLE_LIKE = re.compile(r"^[A-Za-z][A-Za-z /&()-]{2,40}$")
_BOX_PREFIX = re.compile(r"^\s*[│|](?=\s)")
_BULLET = re.compile(r"^\s*(?:[-*•●▸>]|\d+[.)])\s+(.+)$")

STATUS_TONES = {
    "ok": "good", "+": "good", "pass": "good", "found": "good",
    "-": "neutral", "*": "info", "i": "info", "info": "info", "?": "low", "skip": "neutral", "miss": "neutral",
    "!": "medium", "warn": "medium", "warning": "medium", "medium": "medium", "low": "low",
    "x": "high", "error": "high", "err": "high", "fail": "high", "failed": "high", "high": "high", "vuln": "high",
    "critical": "critical",
}


def clean_text(text: str) -> str:
    text = _ANSI.sub("", text or "")
    lines = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        # I keep only the last carriage-return frame so progress counters do not leak into reports.
        lines.append(raw.split("\r")[-1].rstrip())
    return "\n".join(lines)


@dataclass
class _Draft:
    title: str
    kv: list[tuple[str, str]] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    tagged: list[tuple[str, str]] = field(default_factory=list)
    numbered: list[tuple[str, str]] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    text: list[str] = field(default_factory=list)
    nested: dict[str, list[str]] = field(default_factory=dict)

    def empty(self) -> bool:
        return not (self.kv or self.findings or self.tagged or self.numbered or self.bullets or any(self.text) or self.nested)


def _header(line: str) -> str | None:
    match = _STATUS.match(line)
    if match and match.group(1) == "*" and not line.startswith(" ") and _TITLE_LIKE.match(match.group(2).strip()):
        return match.group(2).strip()
    for pattern in (_BOX_HEADER, _BRACKET_HEADER):
        match = pattern.match(line)
        if match:
            return match.group(1).strip()
    stripped = line.strip()
    match = _RULE_HEADER.match(stripped)
    if match and len(stripped) < 90 and re.search(r"[A-Za-z]", match.group(1)) and (stripped[:3] in ("===", "---", "###", "## ")):
        return match.group(1).strip(" =-#")
    if not line.startswith((" ", "\t")):
        match = _COUNT_HEADER.match(stripped)
        if match:
            return f"{match.group(1).strip()} ({match.group(2)})"
        match = _COLON_HEADER.match(stripped)
        if match:
            return match.group(1).strip()
    return None


def _classify(draft: _Draft, line: str) -> None:
    match = _STATUS.match(line)
    if match and _COMPLETION.search(match.group(2)):
        return
    if match:
        draft.findings.append(Finding(STATUS_TONES.get(match.group(1).lower(), "info"), match.group(2).strip()))
        return
    if draft.kv and len(line) - len(line.lstrip()) >= 4 and not _KV.match(line.strip()):
        # I attach deeper-indented lines to the preceding key, which is how list-valued fields are printed.
        draft.nested.setdefault(draft.kv[-1][0], []).append(line.strip().strip('"'))
        return
    match = _NUMBERED.match(line)
    if match:
        draft.numbered.append((match.group(1), match.group(2).strip()))
        return
    match = _TAGGED.match(line)
    if match:
        draft.tagged.append((match.group(1).strip(), match.group(2).strip()))
        return
    match = _KV.match(line)
    if match and not match.group(1).strip().lower().startswith(("http", "www")):
        draft.kv.append((match.group(1).strip(), match.group(2).strip()))
        return
    match = _BULLET.match(line)
    if match:
        draft.bullets.append(match.group(1).strip())
        return
    if draft.numbered and line.startswith("      "):
        index, value = draft.numbered[-1]
        draft.numbered[-1] = (index, value + "\n" + line.strip())
        return
    draft.text.append(line.strip())


def _section(draft: _Draft, mono_text: bool) -> Section:
    section = Section(draft.title)
    section.add(KeyValues(rows=draft.kv, mono=mono_text))
    for key, items in draft.nested.items():
        section.add(Bullets(title=key, items=items, mono=True))
    if draft.tagged:
        kinds = {kind for kind, _value in draft.tagged}
        if len(kinds) == 1:
            section.add(Bullets(title=next(iter(kinds)).title(), items=[value for _kind, value in draft.tagged], mono=True))
        else:
            section.add(Table(columns=["Type", "Value"], rows=[[kind, value] for kind, value in draft.tagged], mono=(1,)))
    if draft.numbered:
        section.add(Table(columns=["#", "Entry"], rows=[[index, value] for index, value in draft.numbered], mono=(1,)))
    section.add(Bullets(items=draft.bullets, mono=mono_text))
    section.add(Findings(items=draft.findings))
    text = "\n".join(draft.text).strip("\n")
    section.add(Text(text=re.sub(r"\n{3,}", "\n\n", text), mono=mono_text))
    return section


def parse_console(text: str, default_title: str = "Results", mono_text: bool = False) -> list[Section]:
    drafts = [_Draft(default_title)]
    for line in clean_text(text).split("\n"):
        if not line.strip():
            continue
        title = _header(line)
        if title:
            drafts.append(_Draft(title))
            continue
        if _SEPARATOR.match(line):
            continue
        _classify(drafts[-1], _BOX_PREFIX.sub("  ", line, count=1))
    return [_section(draft, mono_text) for draft in drafts if not draft.empty()]


def count_findings(sections: list[Section]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for section in sections:
        for block in section.blocks:
            if isinstance(block, Findings):
                for item in block.items:
                    counts[item.severity] = counts.get(item.severity, 0) + 1
    return counts


def first_value(sections: list[Section], *keys: str) -> str:
    wanted = [key.lower() for key in keys]
    for section in sections:
        for block in section.blocks:
            if isinstance(block, KeyValues):
                for key, value in block.rows:
                    if key.lower() in wanted:
                        return str(value)
    return ""
