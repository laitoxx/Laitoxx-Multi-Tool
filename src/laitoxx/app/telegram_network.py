from __future__ import annotations

from collections.abc import Callable

from laitoxx.core.localization.i18n import TRANSLATIONS
from laitoxx.shared.graph.model import Edge, Graph, Node

CAUTION = "Links show public activity in Telegram. They are a reason to check further, not proof that people know each other."
_LINES = {"gift": "-->", "ton": "==>", "transfer": "-.->", "mention": "-.->", "story": "-.->", "personal_channel": "==>", "link": "-.->"}
_NODES = {"user": "Person", "bot": "TelegramBot", "channel": "TelegramChannel", "group": "TelegramGroup"}


def label(item: dict) -> str:
    return f"@{item['username']}" if item["username"] else item["title"] or f"ID {item['id']}"


def english(key: str, values: dict) -> str:
    return TRANSLATIONS["en"][f"tg_{key}"].format(**values)


def reasons(person: dict, say: Callable[[str, dict], str] = english) -> list[str]:
    return [say(f"reason_{item['code']}", {key: value for key, value in item.items() if key != "code"}) for item in person["reasons"]]


def _everyone(report: dict) -> tuple[dict, ...]:
    return report["source"], *report["people"], *report["places"], *report["others"]


def names(report: dict) -> dict[int, str]:
    return {item["key"]: label(item) for item in _everyone(report)}


def between_people(report: dict) -> list[dict]:
    # I leave out channels, groups and bots: they are listed separately with the people around them.
    known = {item["key"] for item in report["people"]}
    return [link for link in report["links"] if {link["from"], link["to"]} <= known]


def network_graph(report: dict, say: Callable[[str, dict], str] = english) -> Graph:
    graph = Graph(name=f"Telegram: {label(report['source'])}", direction="LR")
    nodes: dict[int, Node] = {}
    for item in _everyone(report):
        node = Node.from_type(label(item), _NODES.get(item["kind"], "Custom"))
        node.description = "\n".join([item["title"], say(f"kind_{item['kind']}", {}), *(reasons(item, say) if "reasons" in item else [])]).strip()
        node.image = report.get("pictures", {}).get(item["key"], "")
        node.metadata = {"telegram_id": str(item["id"] or ""), "kind": item["kind"], "username": item["username"],
                         "strength": item.get("strength", "")}
        nodes[item["key"]] = node
        graph.add_node(node)
    for link in report["links"]:
        text = say(f"link_{link['kind']}", {})
        graph.add_edge(Edge(
            nodes[link["from"]].id, nodes[link["to"]].id, label=f"{text}: {link['count']}" if link["count"] > 1 else text,
            edge_type="RelatedTo", mermaid_line=_LINES[link["kind"]], valid_from=link["first"][:10] or None))
    wallets: dict[str, Node] = {}
    for item in (report["source"], *report["people"], *report["places"]):
        for address in item["wallets"]:
            if address not in wallets:
                wallets[address] = Node.from_type(address, "Custom")
                wallets[address].description = "TON"
                graph.add_node(wallets[address])
            graph.add_edge(Edge(nodes[item["key"]].id, wallets[address].id, label="TON", edge_type="Owns"))
    return graph


def network_view(report: dict) -> dict:
    # I shorten the report for an assistant and replace internal keys with readable names.
    known = names(report)
    gifts = {**report["gifts"]}
    people = [{"name": item["title"], "username": item["username"], "id": item["id"], "strength": item["strength"],
               "steps": item["distance"], "reasons": reasons(item), **({"ton_wallets": item["wallets"]} if item["wallets"] else {})}
              for item in report["people"][:60]]
    return {
        **({"ton_check": report["ton_check"]} if "ton_check" in report else {}),
        "source": {key: report["source"][key] for key in ("kind", "id", "title", "username", "wallets")}, "gifts": gifts, "people": people,
        "people_total": len(report["people"]),
        "channels_groups_and_bots": [{"name": item["title"], "username": item["username"], "id": item["id"], "kind": item["kind"],
                                      "reasons": reasons(item)} for item in report["places"][:40]],
        "links_between_others": [
            {"from": known[link["from"]], "to": known[link["to"]], "kind": link["kind"], "count": link["count"], "last": link["last"][:10]}
            for link in between_people(report)[:60]],
        "circles": [[known[key] for key in circle[:20]] for circle in report["circles"][:10]],
        "paths": [{"to": known.get(path["to"], ""), "path": [known[key] for key in path["keys"]]} for path in report["paths"]],
        "coverage": report["coverage"], "note": CAUTION,
    }
