from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .domains import wallet_address

GiftLookup = Callable[[str, Callable[[], bool]], dict]
_RELATIONS = (("owner", "OWNED_IN_TELEGRAM_BY"), ("first_owner", "FIRST_OWNED_BY"), ("first_sender", "FIRST_SENT_BY"))
_EVIDENCE = "Telegram answer through the account of Telegram Worker"


def prepare_gift(engine: Any, target: str, options: Any, cancelled: Callable[[], bool], progress: Callable[[str], None]) -> dict | None:
    if options.gift_lookup is None:
        return None
    progress("Asking Telegram about the gift...")
    identity = engine.resolve_gift(target, public_profiles=options.public_profiles)
    try:
        gift = options.gift_lookup(identity.slug, cancelled)
    except Exception as error:
        # I continue with public pages, because the account can be limited or closed at any moment.
        progress(f"Telegram did not answer about the gift: {error}")
        return None
    gift["wallet_raw"] = wallet_address(engine.scanner.client, gift["owner_wallet"])
    for address, role in ((gift["item_address"], "nft_candidate"), (gift["wallet_raw"], "owner_candidate")):
        if address:
            identity.ton_address_candidates.insert(0, {"address": address, "role": role, "source": "Telegram"})
    owner = gift["owner"]
    if owner and owner["username"] and owner["username"] not in identity.public_profiles:
        identity.public_profiles.append(owner["username"])
    for field in ("title", "model", "symbol", "backdrop"):
        setattr(identity, field, getattr(identity, field) or gift[field] or None)
    identity.evidence.append(_EVIDENCE)
    return gift


def _name(person: dict) -> str:
    return f"@{person['username']}" if person["username"] else person["title"] or f"ID {person['id']}"


def add_telegram_gift(report: dict[str, Any], gift: dict | None) -> None:
    if gift is None:
        return
    report["telegram_gift"] = gift
    graph = report.setdefault("graph", {"nodes": [], "edges": []})
    nodes = {str(row["id"]): row for row in graph["nodes"]}
    source = next((key for key in nodes if key.casefold() == f"gift:{gift['gift']}".casefold()), f"gift:{gift['gift'].casefold()}")
    nodes.setdefault(source, {"id": source, "type": "gift", "label": gift["title"], "details": {"link": gift["link"]}})
    for field, relation in _RELATIONS:
        person = gift[field]
        if not person:
            continue
        key = f"telegram_profile:{person['username'] or person['id']}"
        node = nodes.setdefault(key, {"id": key, "type": "telegram_profile", "label": _name(person), "details": {}})
        node["details"] = {**(node.get("details") or {}), "telegram_id": person["id"], "name": person["title"], "public": True}
        graph["edges"].append({"source": source, "target": key, "relation": relation, "confidence": 1.0, "evidence": [_EVIDENCE]})
        report.setdefault("summary", {})[f"telegram_{field}"] = f"{_name(person)} (ID {person['id']})"
    if not gift["owner"] and gift["owner_name"]:
        # I show only the name: Telegram did not give a profile, because the owner hides it.
        report.setdefault("summary", {})["telegram_owner"] = gift["owner_name"]
    if gift["owner_wallet"]:
        wallet = f"wallet:{gift['wallet_raw'] or gift['owner_wallet']}"
        nodes.setdefault(wallet, {"id": wallet, "type": "wallet", "label": gift["owner_wallet"], "details": {}})
        graph["edges"].append({"source": source, "target": wallet, "relation": "OWNED_BY_WALLET", "confidence": 1.0, "evidence": [_EVIDENCE]})
        report.setdefault("summary", {})["telegram_owner_wallet"] = gift["owner_wallet"]
    graph["nodes"] = list(nodes.values())
