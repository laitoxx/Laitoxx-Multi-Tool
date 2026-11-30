from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .models import MinecraftReport, StorePurchase
from .profiles import catalog
from .transport import Transport

CONTAINERS = (".recent-payment-item, .widget-recent-payments .payment, .recent-purchases .purchase, .panel-recent-payments .item, "
              ".recent-donations .donation, [data-transaction], .community-goal-supporters .supporter, table.recent-payments tr")


def _first(item, selectors: str) -> str:
    node = item.select_one(selectors)
    return node.get_text(" ", strip=True)[:160] if node else ""


def parse_store(html: str, store: str, aliases: list[str], url: str) -> list[StorePurchase]:
    soup = BeautifulSoup(html, "html.parser")
    wanted = {alias.casefold() for alias in aliases}
    purchases = []
    for item in soup.select(CONTAINERS):
        name = _first(item, ".ign, a.player-name, .username, .name, .player, td.ign, td.player")
        if not name:
            image = item.select_one("img[alt], img[data-original-title], [title]")
            name = str(image.get("alt") or image.get("data-original-title") or image.get("title") or "") if image else ""
        # I skip privacy-masked buyers because a partial name cannot be attributed to the target.
        if "*" in name:
            continue
        text = item.get_text(" ", strip=True)
        tokens = {token.casefold() for token in re.findall(r"[A-Za-z0-9_]{2,16}", f"{name} {text}")}
        if not wanted & tokens:
            continue
        purchases.append(StorePurchase(store, _first(item, ".package, .item-name, .product, .description, td.package, td.product") or text[:120],
                                       _first(item, ".price, .amount, .cost, td.price"), _first(item, ".time, .date, .timestamp, td.time"), url))
    return purchases


def scan_stores(transport: Transport, report: MinecraftReport, aliases: list[str], extra: list[str] | None = None) -> None:
    stores = list(dict.fromkeys([*catalog().get("tebex", []), *(extra or [])]))

    def run(store: str):
        found: list[StorePurchase] = []
        states = []
        for path in ("", "/community/recent-purchases"):
            url = store.rstrip("/") + path
            fetch = transport.get(url, timeout=10)
            states.append(fetch.state())
            if fetch.ok:
                found.extend(parse_store(fetch.text, urlparse(store).netloc or store, aliases, url))
        return store, "ok" if "ok" in states else states[0], found

    with ThreadPoolExecutor(max_workers=4) as pool:
        for store, state, found in pool.map(run, stores):
            report.status(f"Store {urlparse(store).netloc or store}", state, f"{len(found)} purchase(s)" if found else "")
            report.purchases.extend(found)
