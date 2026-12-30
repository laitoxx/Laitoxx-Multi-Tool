from __future__ import annotations

from collections import Counter, deque
from datetime import UTC, datetime
from typing import Any

from .network_model import POPULAR, Link, Network
from .profile import when

PEOPLE = 300
NAMES = 5
_STRENGTH = {"strong": 0, "medium": 1, "weak": 2, "indirect": 3}
_INDIRECT = {"wallet", "places", "links_out", "links_in", "links_mutual"}
_PERSONAL = {"shared", "places", "surname"}
_DIRECT_SIGNS = {"mention": "mention", "story": "story", "personal_channel": "personal_channel"}


def _near(date: datetime, birthday: Any) -> bool:
    days = []
    for year in (date.year - 1, date.year, date.year + 1):
        try:
            days.append(abs((date.date() - datetime(year, birthday.month, birthday.day).date()).days))
        except ValueError:
            continue
    return bool(days) and min(days) <= 1


def _reasons(network: Network, root: int, key: int, birthday: Any) -> list[dict]:
    reasons = []

    def add(code: str, **values) -> None:
        reasons.append({"code": code, **values})

    incoming, outgoing = network.links.get((key, root, "gift")), network.links.get((root, key, "gift"))
    if incoming and outgoing:
        add("mutual")
    for code, link in (("gave", incoming), ("received", outgoing)):
        if link:
            add(code, count=link.count, months=len({(date.year, date.month) for date in link.dates}))
    if incoming and birthday and any(_near(date, birthday) for date in incoming.dates):
        add("birthday")
    if any(link and link.messages for link in (incoming, outgoing)):
        add("message")
    for kind, code in _DIRECT_SIGNS.items():
        if (root, key, kind) in network.links or (key, root, kind) in network.links:
            add(code)
    if (key, root, "transfer") in network.links or (root, key, "transfer") in network.links:
        add("transfer")
    if network.shared_wallets(root, key):
        add("wallet")
    names = [(getattr(network.entities.get(item), "last_name", None) or "").strip().casefold() for item in (root, key)]
    if len(names[0]) > 2 and names[0] == names[1]:
        add("surname")
    crowded, own, theirs = network.crowded(), network.own(root), network.own(key)
    pairs = [(source, target) for source, target, kind in network.links if kind == "link" and target not in crowded]
    if key not in own:
        outgoing_links = any(source in own and target in theirs for source, target in pairs)
        incoming_links = any(source in theirs and target in own for source, target in pairs)
        if outgoing_links or incoming_links:
            add("links_mutual" if outgoing_links and incoming_links else "links_out" if outgoing_links else "links_in")
    places = (network.linked_places(root) & network.linked_places(key)) - crowded - own - theirs
    if places and key not in own:
        titles = sorted(item["username"] and f"@{item['username']}" or item["title"] for item in map(network.describe, places))
        add("places", count=len(places), names=", ".join(titles[:NAMES]))
    shared = sum(map(network.person, (network.neighbors[key] & network.neighbors[root]) - {key, root} - crowded))
    if shared:
        add("shared", count=shared)
    return reasons


def _place(network: Network, root: int, key: int, people: list[int], birthday: Any) -> dict:
    # I describe a channel, a group or a bot by the people around it and give it no strength.
    reasons = [item for item in _reasons(network, root, key, birthday) if item["code"] not in _PERSONAL]
    around = [item for item in people if network.linked_places(item) & {key} or key in network.neighbors[item]]
    if around:
        titles = [item["username"] and f"@{item['username']}" or item["title"] or f"ID {item['id']}" for item in map(network.describe, around)]
        reasons.append({"code": "around", "count": len(around), "names": ", ".join(titles[:NAMES])})
    holder = network.holders.get(key)
    return {"key": key, **network.describe(key), "reasons": reasons, "people": len(around), "wallets": sorted(holder.wallets) if holder else []}


def _strength(reasons: list[dict], direct: bool, popular: bool) -> str:
    found = {item["code"]: item for item in reasons}
    lasting = any(found.get(code, {}).get("months", 0) >= 2 and found[code]["count"] >= 3 for code in ("gave", "received") if code in found)
    # I do not call a fan of a popular profile a close contact only because of many gifts.
    if {"mutual", "wallet", "personal_channel", "links_mutual"} & set(found) or lasting and not popular:
        return "strong"
    if "links_out" in found or "links_in" in found and not popular or found.get("places", {}).get("count", 0) >= 2:
        return "medium"
    if not direct:
        return "indirect"
    gifts = max((found[code]["count"] for code in ("gave", "received") if code in found), default=0)
    if gifts and {"mention", "story", "surname"} & set(found):
        return "strong"
    if "received" in found or {"mention", "story", "birthday"} & set(found) or not popular and (gifts >= 2 or "message" in found):
        return "medium"
    return "weak"


def _paths(network: Network, root: int) -> dict[int, int]:
    previous, queue, crowded = {root: root}, deque([root]), network.crowded() - {root}
    while queue:
        key = queue.popleft()
        if key in crowded:
            continue
        for other in sorted(network.neighbors[key]):
            if other not in previous:
                previous[other] = key
                queue.append(other)
    return previous


def _path(previous: dict[int, int], key: int) -> list[int]:
    if key not in previous:
        return []
    path = [key]
    while previous[path[-1]] != path[-1]:
        path.append(previous[path[-1]])
    return path[::-1]


def _circles(links: list[Link], root: int, shown: set[int]) -> list[list[int]]:
    import networkx

    graph = networkx.Graph()
    for link in links:
        if root not in (link.source, link.target) and {link.source, link.target} <= shown:
            weight = graph.get_edge_data(link.source, link.target, {"weight": 0})["weight"]
            graph.add_edge(link.source, link.target, weight=weight + link.count)
    if not graph:
        return []
    groups = networkx.community.louvain_communities(graph, weight="weight", seed=1)
    return sorted((sorted(group) for group in groups if len(group) > 2), key=lambda group: (-len(group), group))


def analyze(network: Network, root: int, compared: list[int], birthday: Any, stopped: str) -> dict:
    previous, own = _paths(network, root), network.holders.get(root)
    popular = bool(own and own.total >= POPULAR)
    people = []
    for key in previous:
        if key == root or not network.person(key):
            continue
        path, direct = _path(previous, key), key in network.neighbors[root]
        reasons = _reasons(network, root, key, birthday)
        if not (direct or key in compared or any(
                item["code"] in _INDIRECT or item["code"] == "shared" and item["count"] >= 2 for item in reasons)):
            continue
        holder = network.holders.get(key)
        people.append({
            "key": key, **network.describe(key), "strength": _strength(reasons, direct, popular), "distance": len(path) - 1,
            "reasons": reasons, "read": holder is not None and key not in network.unread, "gifts_total": holder.total if holder else None,
            "wallets": sorted(holder.wallets) if holder else []})
    people.sort(key=lambda item: (item["key"] not in compared, _STRENGTH[item["strength"]], -len(item["reasons"]),
                                  -sum(reason.get("count", 0) for reason in item["reasons"]), item["key"]))
    paths = {key: _path(previous, key) for key in compared}
    near = [item["key"] for item in people[:PEOPLE]]
    places = [_place(network, root, key, near, birthday) for key in previous if key != root and not network.person(key)]
    places = [item for item in places if item["key"] in network.neighbors[root] | network.linked_places(root) or item["key"] in compared
              or item["people"] >= 2]
    places.sort(key=lambda item: (item["key"] not in compared, -item["people"], -len(item["reasons"]), item["key"]))
    places = places[:PEOPLE]
    shown = {root, *near, *(item["key"] for item in places), *(key for path in paths.values() for key in path)}
    links = [link for link in network.links.values() if {link.source, link.target} <= shown]
    months = Counter(f"{date:%Y-%m}" for link in links if link.target == root and link.kind == "gift" for date in link.dates)
    listed = {*near, *(item["key"] for item in places)}
    return {
        "source": {"key": root, **network.describe(root), "wallets": sorted(own.wallets) if own else []},
        "gifts": {"total": own.total if own else 0, "read": own.read if own else 0, "hidden": own.hidden if own else 0,
                  "popular": popular, "months": dict(sorted(months.items()))},
        "people": people[:PEOPLE], "places": places, "others": [{"key": key, **network.describe(key)} for key in sorted(shown - listed - {root})],
        "links": [link.report() for link in sorted(links, key=lambda item: (-item.count, item.source, item.target))],
        "circles": _circles(links, root, {key for key in shown if network.person(key)}),
        "paths": [{"to": key, "keys": path} for key, path in paths.items()],
        "coverage": {"profiles": len(network.holders) - len(network.unread), "unread": len(network.unread), "found": len(previous) - 1,
                     "stopped": stopped},
        "collected_at": when(datetime.now(UTC)),
    }
