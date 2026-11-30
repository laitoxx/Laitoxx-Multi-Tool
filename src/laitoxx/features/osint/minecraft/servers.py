from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.parse import quote

from bs4 import BeautifulSoup

from .models import MinecraftReport, ServerRecord
from .transport import Transport

STATISTIC_URL = "https://minecraft-statistic.net/en/player/{}.html"
STATUS_URL = "https://api.mcsrvstat.us/3/{}"


def _epoch(value: str) -> str:
    try:
        return datetime.fromtimestamp(int(value), tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def parse_statistic(html: str, alias: str = "") -> tuple[list[ServerRecord], dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    records, seen = [], set()
    for item in soup.select(".player-servers"):
        title = item.select_one("a.lv-title")
        ip = item.select_one("li.copy-ip")
        name = title.get_text(strip=True) if title else ""
        address = (ip.get("data-clipboard-text") or ip.get_text(strip=True)) if ip else ""
        key = (name.casefold(), address.casefold())
        if not name or key in seen:
            continue
        seen.add(key)
        last = item.select_one('li[title^="Last game"]')
        last_seen = last["title"].replace("Last game on the server", "").strip() if last else _epoch(item.get("data-last-visit", ""))
        seconds = item.get("data-total-time", "")
        hours = round(int(seconds) / 3600, 1) if seconds.isdigit() else 0.0
        records.append(ServerRecord(name, address.strip(), last_seen, hours, alias, page_url=title.get("href", "") if title else ""))
    facts = {}
    table = soup.select_one("table")
    if table is not None:
        text = table.get_text(" ", strip=True)
        for label in ("State", "UUID", "Statistics start date", "Last played"):
            match = re.search(rf"{label}:\s*(.+?)(?=\s+(?:State|UUID|Statistics start date|Last played):|$)", text)
            if match:
                facts[label] = match.group(1).strip()
    return records, facts


def enrich(transport: Transport, record: ServerRecord, aliases: set[str]) -> None:
    if not record.address:
        return
    fetch = transport.get(STATUS_URL.format(quote(record.address.split("/")[0])), timeout=8)
    data = fetch.json() if fetch.ok else None
    if not isinstance(data, dict):
        return
    record.online = bool(data.get("online"))
    motd = (data.get("motd") or {}).get("clean") or []
    record.motd = " | ".join(line.strip() for line in motd if str(line).strip())[:300] if isinstance(motd, list) else str(motd)[:300]
    record.version = str(data.get("version") or "")[:80]
    players = data.get("players") or {}
    record.players_online, record.players_max = players.get("online"), players.get("max")
    names = {str(item.get("name", "")).casefold() for item in players.get("list") or [] if isinstance(item, dict)}
    record.player_present = bool(names & aliases)


def scan_servers(transport: Transport, report: MinecraftReport, aliases: list[str], enrich_limit: int = 25, progress=None) -> dict:
    facts: dict[str, dict] = {}
    for index, alias in enumerate(aliases[:8], 1):
        fetch = transport.get(STATISTIC_URL.format(quote(alias)))
        report.status(f"minecraft-statistic.net ({alias})", fetch.state(), fetch.error, fetch.elapsed_ms)
        if progress:
            progress(index, len(aliases[:8]), alias)
        if not fetch.ok:
            continue
        records, alias_facts = parse_statistic(fetch.text, alias)
        report.servers.extend(records)
        if alias_facts:
            facts[alias] = alias_facts
    report.servers.sort(key=lambda record: record.last_seen, reverse=True)
    lowered = {alias.casefold() for alias in aliases}
    targets = [record for record in report.servers if record.address][:enrich_limit]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda record: enrich(transport, record, lowered), targets))
    if targets:
        online = sum(1 for record in targets if record.online)
        report.status("mcsrvstat.us", "ok", f"{online}/{len(targets)} servers online")
    return facts
