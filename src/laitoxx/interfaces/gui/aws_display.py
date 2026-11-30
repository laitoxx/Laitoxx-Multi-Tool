from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.advanced_web_scanner.catalog import PROVIDERS

TECHNICAL_SUFFIX = re.compile(
    r"\s*(\(.*?\)|Reverse DNS|Reverse IP|Reverse WHOIS|Public API|CT Search|Search & Facets|DNS-over-HTTPS"
    r"|exposure intelligence|Security Advisories|Community|Lite|CDX|Index)\s*",
    re.I,
)
RATE = re.compile(r"^(~?\d+)(?:\s+[a-z ]+?)?\s*/\s*(?:(\d+)\s+)?(sec|min|hour|day|days|week)$")
PLAIN_SOURCES = {
    "dns", "rdap", "crtsh", "nvd", "kev", "epss", "osv", "tls", "naabu", "httpx", "nuclei", "wpscan",
    "internetdb", "shodan_account",
}
ACCESS_KEYS = {"anonymous": "aws_anonymous", "key": "aws_api_key", "auto": "aws_auto"}
_BY_NAME = {spec.name.lower(): spec for spec in PROVIDERS}
_BY_ID = {spec.id: spec for spec in PROVIDERS}


def service_brand(name: str) -> str:
    # I keep only the service brand so labels do not describe how the lookup works.
    return TECHNICAL_SUFFIX.sub(" ", name).strip() or name


def source_title(value: str) -> str:
    spec = _BY_ID.get(value) or _BY_NAME.get(str(value).lower())
    if spec and spec.id in PLAIN_SOURCES:
        return translator.get(f"aws_src_{spec.id}")
    return service_brand(spec.name if spec else str(value))


def access_text(mode: str) -> str:
    key = ACCESS_KEYS.get(mode)
    return translator.get(key) if key else mode


def limit_text(label: str) -> str:
    match = RATE.match(label.strip())
    if not match:
        return translator.get("aws_limit_unknown")
    count, amount, unit = match.groups()
    period = translator.get(f"aws_period_{unit}")
    return translator.get("aws_rate", count=count, period=f"{amount} {period}" if amount else period)


def reset_text(value: str | None) -> str:
    if not value or value == "unknown":
        return translator.get("aws_reset_unknown")
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return translator.get("aws_reset_unknown")


def quota_text(status) -> str:
    if status.remaining is None:
        return f"{access_text(status.mode)} · {limit_text(status.label)}"
    return translator.get(
        "aws_quota_value", mode=access_text(status.mode), remaining=status.remaining, reset=reset_text(status.reset_at)
    )


def confidence_text(value: str) -> str:
    if value in ("high", "medium", "low"):
        return translator.get(f"aws_confidence_{value}")
    return humanize(value)


def humanize(value: Any) -> str:
    return str(value).replace("_", " ").strip().capitalize()


def _lines(value: Any, indent: int = 0) -> list[str]:
    pad = "  " * indent
    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                if item:
                    lines.append(f"{pad}{humanize(key)}:")
                    lines += _lines(item, indent + 1)
            elif item not in (None, ""):
                lines.append(f"{pad}{humanize(key)}: {item}")
        return lines
    if isinstance(value, list):
        lines = []
        for item in value[:200]:
            if isinstance(item, (dict, list)):
                lines += _lines(item, indent)
                lines.append("")
            else:
                lines.append(f"{pad}- {item}")
        return lines
    return [f"{pad}{value}"]


def _entity_value(entity_id: str) -> str:
    # I drop the internal kind prefix from entity identifiers such as "domain:example.com".
    return str(entity_id).split(":", 1)[-1]


def source_details(result) -> str:
    lines = [source_title(result.name), translator.get(f"aws_status_{result.status}"), ""]
    lines += _lines(result.data)
    if result.entities:
        lines += ["", translator.get("aws_found_items") + ":"]
        lines += [f"  {humanize(item.kind)}: {item.value}" for item in result.entities[:300]]
    if result.relations:
        lines += ["", translator.get("aws_found_links") + ":"]
        lines += [
            f"  {_entity_value(item.source)} - {humanize(item.relation)} - {_entity_value(item.target)}"
            for item in result.relations[:300]
        ]
    return "\n".join(lines).strip()
