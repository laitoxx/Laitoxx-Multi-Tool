from __future__ import annotations

import re
from collections import defaultdict

from .identity import USERNAME
from .models import Correlation, MinecraftReport

ALT_PATTERNS = (
    re.compile(r"(?:alt|alts|twink|альт|твинк|мульти|multi[- ]?account)\w*\s*(?:of|от|аккаунт|account)?\s*[:\-]?\s*@?([A-Za-z0-9_]{3,16})", re.I),
    re.compile(r"([A-Za-z0-9_]{3,16})\s*(?:'s)?\s*(?:alt|twink|альт|твинк)\b", re.I),
    re.compile(r"(?:ban evasion|обход бана|evading)\D{0,20}([A-Za-z0-9_]{3,16})", re.I),
)
STOP_WORDS = {"account", "accounts", "ban", "banned", "player", "the", "for", "and", "evasion", "using", "аккаунт"}
WEIGHTS = {"sanction": 0.6, "history": 0.95, "discord": 0.85, "profile": 0.5}


def _level(score: float) -> str:
    return "confirmed" if score >= 0.9 else "high" if score >= 0.75 else "medium" if score >= 0.5 else "low"


def _composite(weights: list[float]) -> float:
    product = 1.0
    for weight in weights:
        product *= 1.0 - max(0.0, min(0.9999, weight))
    return round(1.0 - product, 3)


def correlate(report: MinecraftReport) -> list[Correlation]:
    identity = report.identity
    if identity is None:
        return []
    own = {alias.casefold() for alias in identity.aliases}
    evidence: dict[str, list[tuple[str, float, str]]] = defaultdict(list)
    for change in identity.history:
        if change.username.casefold() == identity.username.casefold():
            continue
        evidence[change.username].append(("former nickname", WEIGHTS["history"], f"Name history records {change.username} {change.changed_at}".strip()))
    for sanction in report.sanctions:
        for pattern in ALT_PATTERNS:
            for name in pattern.findall(sanction.reason or ""):
                if USERNAME.fullmatch(name) and name.casefold() not in own and name.casefold() not in STOP_WORDS:
                    evidence[name].append(("alt mentioned in sanction", WEIGHTS["sanction"], f"{sanction.network}: {sanction.reason[:160]}"))
    for hit in report.profiles:
        for field, value in hit.fields.items():
            if re.search(r"alt|alias|username|ign|nick", field, re.I) and isinstance(value, str):
                for name in re.findall(r"\b[A-Za-z0-9_]{3,16}\b", value):
                    if name.casefold() not in own and not name.isdigit():
                        evidence[name].append(("listed on profile", WEIGHTS["profile"], f"{hit.site} field {field}"))
    correlations = []
    for name, items in evidence.items():
        relations = sorted({relation for relation, _weight, _text in items})
        score = _composite([weight for _relation, weight, _text in items])
        correlations.append(Correlation(name, ", ".join(relations), "; ".join(dict.fromkeys(text for *_rest, text in items))[:500], _level(score)))
    if any(record.source == "minecraft-statistic.net" for record in report.servers):
        correlations.append(Correlation(identity.username, "nickname on offline-mode servers",
                                        f"Offline-mode servers identify players by name; offline UUID {identity.offline_uuid} may belong to other people.", "low"))
    order = {"confirmed": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(correlations, key=lambda item: order.get(item.confidence, 4))
