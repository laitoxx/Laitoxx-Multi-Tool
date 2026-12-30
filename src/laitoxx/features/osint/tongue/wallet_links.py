from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from laitoxx.core.settings.paths import REPORTS_DIR
from laitoxx.shared.identifiers import ton_address

from .domain.primitives import safe_int, ts_to_iso
from .domains import wallet_address
from .provider.public_labels import PublicLabelClient
from .provider.toncenter import OperationCancelled, TonCenterClient, TonCenterError

MAX_WALLETS = 30
MAX_MESSAGES = 3000
MIN_NANO = 10_000_000


def _exchanges(cancelled: Callable[[], bool]) -> set[str]:
    labels = PublicLabelClient(Path(REPORTS_DIR) / "tongue" / "public_label_cache", cancelled, request_budget=1)
    labels.load_catalog()
    return {address for address, row in labels.labels.items() if row["exchange_id"]}


def find_transfers(addresses: list[str], cancelled: Callable[[], bool] = lambda: False, client: Any = None,
                   exchanges: Callable[[Callable[[], bool]], set[str]] = _exchanges) -> dict:
    # I ask only for outgoing messages: every transfer between two known wallets leaves one of them.
    client = client or TonCenterClient(cancel_check=cancelled)
    result: dict[str, Any] = {"transfers": [], "checked": [], "partial": [], "skipped": [], "stopped": False}
    try:
        services = exchanges(cancelled)
        found = {address: wallet_address(client, address) for address in addresses}
        wallets = {raw: address for address, raw in found.items() if raw}
        result["skipped"] = [address for address, raw in found.items() if not raw or raw in services]
        chosen = {raw: address for raw, address in wallets.items() if raw not in services}
        result["skipped"] += list(chosen.values())[MAX_WALLETS:]
        chosen = dict(list(chosen.items())[:MAX_WALLETS])
        for raw, address in chosen.items():
            try:
                rows, _context = client.paginate("messages", "messages", {"source": raw, "sort": "desc"}, MAX_MESSAGES, 1000)
            except TonCenterError:
                result["partial"].append(address)
                continue
            result["checked"].append(address)
            if len(rows) >= MAX_MESSAGES:
                result["partial"].append(address)
            result["transfers"] += _group(raw, rows, chosen)
    except OperationCancelled:
        result["stopped"] = True
    return result


def _group(source: str, rows: list[dict], wallets: dict[str, str]) -> list[dict]:
    found: dict[str, list[tuple[int, int]]] = {}
    for row in {str(row.get("hash")): row for row in rows}.values():
        target, value = ton_address(str(row.get("destination") or "")), safe_int(row.get("value"))
        # I skip dust, because anyone can send it to any wallet as an advertisement.
        if target in wallets and target != source and value >= MIN_NANO and not row.get("bounced"):
            found.setdefault(target, []).append((safe_int(row.get("created_at")), value))
    return [{"from": wallets[source], "to": wallets[target], "count": len(items), "ton": round(sum(value for _time, value in items) / 1e9, 2),
             "first": ts_to_iso(min(items)[0]) or "", "last": ts_to_iso(max(items)[0]) or ""} for target, items in found.items()]
