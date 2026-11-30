from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlparse

from bs4 import BeautifulSoup

from .models import MinecraftReport, Sanction
from .profiles import catalog
from .transport import Transport

COLUMNS = {
    "kind": re.compile(r"^type$|тип|punishment|наказание", re.I),
    "player": re.compile(r"player|игрок|target|name|ник", re.I),
    "staff": re.compile(r"banned by|staff|moderator|admin|модератор|забанил|operator|администратор|выдал", re.I),
    "reason": re.compile(r"reason|причина|комментарий", re.I),
    "date": re.compile(r"^date|дата|время|banned on|выдан", re.I),
    "expires": re.compile(r"expires|срок|окончание|until|duration|длительность", re.I),
}
_ACTIVE = re.compile(r"active|permanent|навсегда|активн|never|perm", re.I)
_EXPIRED = re.compile(r"expired|unbanned|истек|снят|разбан", re.I)


def _columns(header: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for index, title in enumerate(header):
        for name, pattern in COLUMNS.items():
            if name not in found and pattern.search(title):
                found[name] = index
                break
    return found


def parse_litebans(html: str, network: str, username: str, url: str = "") -> list[Sanction]:
    soup = BeautifulSoup(html, "html.parser")
    records = []
    for table in soup.select("table"):
        rows = table.select("tr")
        if len(rows) < 2:
            continue
        header = [" ".join(cell.get_text(" ").split()) for cell in rows[0].select("th, td")]
        columns = _columns(header)
        if "reason" not in columns and "date" not in columns:
            continue
        for row in rows[1:]:
            cells = [" ".join(cell.get_text(" ").split()) for cell in row.select("td")]
            if len(cells) < 2:
                continue

            def cell(name: str, cells: list[str] = cells, columns: dict[str, int] = columns) -> str:
                index = columns.get(name)
                return cells[index] if index is not None and index < len(cells) else ""

            player = cell("player")
            # I require an exact nickname match because LiteBans search pages also list similar names.
            if player and username.casefold() not in player.casefold().split():
                continue
            expires = cell("expires")
            active = True if _ACTIVE.search(expires) else False if _EXPIRED.search(expires) else None
            records.append(Sanction(network, cell("kind") or "ban", cell("reason"), cell("staff"), cell("date"), expires, active, url))
    return records


def scan_sanctions(transport: Transport, report: MinecraftReport, aliases: list[str], extra: list[str] | None = None) -> None:
    # I only query panels the operator confirmed, because public LiteBans hosts change often and dead hosts waste the budget.
    panels = [*catalog().get("litebans", []), *({"name": urlparse(url).netloc or url, "url": url} for url in extra or [] if "{username}" in url)]
    if not panels:
        report.status("LiteBans panels", "skipped", "add panel URLs with {username} in the search options")
        return
    jobs = [(panel, alias) for panel in panels for alias in aliases[:3]]

    def run(job):
        panel, alias = job
        url = panel["url"].format(username=quote(alias))
        fetch = transport.get(url, timeout=10)
        records = parse_litebans(fetch.text, panel["name"], alias, url) if fetch.ok else []
        return panel["name"], alias, fetch.state(), records

    with ThreadPoolExecutor(max_workers=4) as pool:
        for network, alias, state, records in pool.map(run, jobs):
            report.status(f"{network} bans ({alias})", state, f"{len(records)} record(s)" if records else "")
            report.sanctions.extend(records)
