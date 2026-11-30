from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from laitoxx.shared.reports import Findings, KeyValues, Metric, Report, Section, Table
from laitoxx.shared.reports.text_parser import clean_text, count_findings

TOOL_KINDS = {
    "IOC Extractor": "ioc_extractor", "Check IP": "check_ip", "Domain Intelligence": "domain_intel",
    "Email OSINT": "email_osint", "Phone OSINT": "phone_osint", "Person Search": "person_search",
    "Database search": "database_search", "Check MAC-address": "mac_lookup", "Google Osint": "google_osint",
    "Search Nick": "username_osint", "Web Crawler": "web_crawler", "Masscan Scanner": "masscan",
    "HTTP Inspector": "http_inspector", "Tech Detector": "tech_detector", "CMS Audit": "cms_audit",
    "Text Hasher": "text_hasher", "Hash Identifier": "hash_identifier", "Rainbow Table Gen": "rainbow_table",
    "JWT Analyzer": "jwt_analyzer", "Web Security Tools": "web_security", "Text Cipher": "text_cipher",
    "Password Generator": "password_generator", "Regex Tester": "regex_tester", "CIDR Calculator": "cidr",
    "Image Search": "image_search", "Metadata Viewer": "metadata_viewer", "Steganography": "steganography",
    "Advanced Web Scanner": "advanced_web_scanner", "TONgue": "tongue", "CogniPass": "cognipass",
    "Minecraft Nickname Search": "minecraft",
}
SECRET_KEYS = {"password", "token", "key", "secret", "wordlist", "api_key"}


@dataclass
class ConsoleContext:
    tool: str
    input: Any
    output: str
    plugin: Any = None
    extras: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        return clean_text(self.output)


def describe_input(value: Any, limit: int = 140) -> str:
    if value is None:
        return ""
    if isinstance(value, Mapping):
        parts = []
        for key, item in value.items():
            if item in (None, "", False) or isinstance(item, (dict, list)):
                continue
            shown = "hidden" if any(token in str(key).lower() for token in SECRET_KEYS) and key != "text" else item
            parts.append(f"{key}={shown}")
        text = ", ".join(parts)
    else:
        text = str(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def subject_of(value: Any, *keys: str) -> str:
    if isinstance(value, Mapping):
        for key in keys or ("target", "url", "query", "text", "hash", "token", "cidr", "pattern"):
            if value.get(key):
                return describe_input(value[key], 90)
        return describe_input(value, 90)
    return describe_input(value, 90)


def new_report(kind: str, title: str, context: ConsoleContext | None = None, subject: str = "", subtitle: str = "") -> Report:
    report = Report(kind=kind, title=title, subject=subject, subtitle=subtitle)
    if context is not None:
        report.meta.append(("Tool", context.tool))
        shown = describe_input(context.input)
        if shown and shown != subject:
            report.meta.append(("Input", shown))
    return report


def severity_metrics(sections: list[Section]) -> list[Metric]:
    counts = count_findings(sections)
    issues = sum(counts.get(key, 0) for key in ("critical", "high"))
    warnings = counts.get("medium", 0)
    passed = counts.get("good", 0)
    metrics = []
    if issues or warnings or passed:
        metrics.append(Metric("Issues", issues, "high" if issues else "good"))
        metrics.append(Metric("Warnings", warnings, "medium" if warnings else "good"))
        metrics.append(Metric("Passed", passed, "good"))
    return metrics


def overall_tone(sections: list[Section]) -> str:
    counts = count_findings(sections)
    for tone in ("critical", "high", "medium"):
        if counts.get(tone):
            return tone
    return "good"


def lift_findings(sections: list[Section], title: str = "Key findings") -> Section | None:
    items = []
    for section in sections:
        for block in section.blocks:
            if isinstance(block, Findings):
                items.extend(item for item in block.items if item.severity in ("critical", "high", "medium"))
    if not items:
        return None
    lifted = Section(title, intro="Issues and warnings collected from every check, most severe first.")
    order = {"critical": 0, "high": 1, "medium": 2}
    lifted.add(Findings(items=sorted(items, key=lambda item: order.get(item.severity, 3))))
    return lifted


def kv_lookup(sections: Iterable[Section], *names: str) -> str:
    wanted = {name.lower() for name in names}
    for section in sections:
        for block in section.blocks:
            if isinstance(block, KeyValues):
                for key, value in block.rows:
                    if key.lower().rstrip(":") in wanted:
                        return str(value)
    return ""


def table_rows(sections: Iterable[Section], title_fragment: str = "") -> list[list[Any]]:
    rows = []
    for section in sections:
        if title_fragment and title_fragment.lower() not in section.title.lower():
            continue
        for block in section.blocks:
            if isinstance(block, Table):
                rows.extend(block.rows)
    return rows


def first_number(text: str, default: int = 0) -> int:
    match = re.search(r"-?\d+", text or "")
    return int(match.group()) if match else default
