from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from laitoxx.shared.graph.model import NODE_TYPES, Graph, Node

SEVERITIES = ("high", "medium", "low", "info")
KINDS = ("node", "linked", "same")
MAX_FILE = 1_000_000
MAX_TEXT = 500
_IDENTIFIER = re.compile(r"[a-z0-9_]{1,60}")


class RuleError(ValueError):
    pass


@dataclass(frozen=True)
class Selector:
    types: frozenset[str] = frozenset()
    label: re.Pattern | None = None
    fields: tuple[tuple[str, re.Pattern], ...] = ()
    # I keep pairs of field and days: the date is not older than that, or comes within that many days.
    younger: tuple[tuple[str, int], ...] = ()
    expires: tuple[tuple[str, int], ...] = ()

    def matches(self, node: Node, today: date) -> bool:
        if self.types and node.node_type not in self.types:
            return False
        if self.label and not self.label.search(node.label[:MAX_TEXT]):
            return False
        if any(not pattern.search(value_of(node, name)) for name, pattern in self.fields):
            return False
        for name, days in self.younger:
            moment = _date(value_of(node, name))
            if moment is None or not 0 <= (today - moment).days <= days:
                return False
        for name, days in self.expires:
            moment = _date(value_of(node, name))
            if moment is None or (moment - today).days > days:
                return False
        return True


@dataclass(frozen=True)
class Rule:
    identifier: str
    kind: str
    severity: str
    title: str
    advice: str
    nodes: Selector
    neighbors: Selector = field(default_factory=Selector)
    relation: str = ""
    same: tuple[str, ...] = ()
    distinct: str = ""
    minimum: int = 1
    builtin: bool = False


@dataclass(frozen=True)
class Insight:
    rule: Rule
    node_ids: tuple[str, ...]
    labels: tuple[str, ...]
    value: str = ""


def value_of(node: Node, name: str) -> str:
    return (node.label if name == "label" else str(node.metadata.get(name) or "")).strip()[:MAX_TEXT]


def _date(text: str) -> date | None:
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _regex(value, where: str) -> re.Pattern:
    try:
        return re.compile(value, re.IGNORECASE)
    except (re.error, TypeError, RecursionError) as error:
        raise RuleError(f"{where}: wrong regular expression ({error})") from error


def _days(value, where: str) -> tuple[tuple[str, int], ...]:
    if not isinstance(value, dict) or any(not isinstance(days, int) or isinstance(days, bool) or days < 0 for days in value.values()):
        raise RuleError(f"{where}: expected field names with numbers of days")
    return tuple(value.items())


def _only(data, allowed: set[str], where: str) -> dict:
    if not isinstance(data, dict):
        raise RuleError(f"{where}: expected an object")
    if unknown := sorted(set(data) - allowed):
        raise RuleError(f"{where}: unknown fields: {', '.join(unknown)}")
    return data


def _selector(data, where: str) -> Selector:
    data = _only(data, {"types", "label", "fields", "younger_than_days", "expires_within_days"}, where)
    types = data.get("types", [])
    if not isinstance(types, list) or any(item not in NODE_TYPES for item in types):
        raise RuleError(f"{where}: unknown node type in {types}")
    fields = data.get("fields", {})
    if not isinstance(fields, dict):
        raise RuleError(f"{where}: fields must be an object")
    return Selector(
        frozenset(types), _regex(data["label"], where) if "label" in data else None,
        tuple((name, _regex(pattern, where)) for name, pattern in fields.items()),
        _days(data.get("younger_than_days", {}), where), _days(data.get("expires_within_days", {}), where),
    )


def parse_rule(data, builtin: bool = False) -> Rule:
    where = f"rule {data.get('id', '?')}" if isinstance(data, dict) else "rule"
    data = _only(data, {"id", "kind", "severity", "title", "advice", "nodes", "neighbors", "relation", "same", "distinct", "minimum"}, where)
    if not isinstance(data.get("id"), str) or not _IDENTIFIER.fullmatch(data["id"]):
        raise RuleError(f"{where}: id must consist of small Latin letters, digits and underscores")
    kind, severity = data.get("kind", "node"), data.get("severity", "info")
    if kind not in KINDS or severity not in SEVERITIES:
        raise RuleError(f"{where}: kind must be one of {', '.join(KINDS)}; severity must be one of {', '.join(SEVERITIES)}")
    minimum = data.get("minimum", 1 if kind == "node" else 2)
    if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 1:
        raise RuleError(f"{where}: minimum must be a positive number")
    texts = {name: data.get(name, "") for name in ("title", "advice", "relation", "distinct")}
    if any(not isinstance(text, str) for text in texts.values()) or not (builtin or texts["title"].strip()):
        raise RuleError(f"{where}: title is required; title, advice, relation and distinct must be texts")
    same = data.get("same", [])
    if not isinstance(same, list) or any(not isinstance(name, str) for name in same) or (kind == "same") != bool(same) or texts["distinct"] and not same:
        raise RuleError(f"{where}: same must list fields; same and distinct are used only with the kind same")
    return Rule(
        data["id"], kind, severity, texts["title"][:200], texts["advice"][:1000], _selector(data.get("nodes", {}), f"{where}, nodes"),
        _selector(data.get("neighbors", {}), f"{where}, neighbors"), texts["relation"], tuple(same), texts["distinct"], minimum, builtin,
    )


def load_rules(bundled: Path, folder: Path | None = None) -> tuple[list[Rule], list[str]]:
    # I collect errors of user files, so one broken rule does not switch off the others.
    rules = [parse_rule(item, builtin=True) for item in json.loads(bundled.read_text(encoding="utf-8"))]
    known, problems = {rule.identifier for rule in rules}, []
    for path in sorted(folder.glob("*.json")) if folder and folder.is_dir() else ():
        try:
            if path.stat().st_size > MAX_FILE:
                raise RuleError("the file is too large")
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, RecursionError) as error:
            problems.append(f"{path.name}: {error}")
            continue
        for item in data if isinstance(data, list) else [data]:
            try:
                rule = parse_rule(item)
                if rule.identifier in known:
                    raise RuleError(f"rule {rule.identifier}: this id is already used")
            except RuleError as error:
                problems.append(f"{path.name}: {error}")
                continue
            known.add(rule.identifier)
            rules.append(rule)
    return rules, problems


def _insight(rule: Rule, nodes: list[Node], value: str = "") -> Insight:
    return Insight(rule, tuple(node.id for node in nodes), tuple(node.label for node in nodes), value)


def _linked(rule: Rule, graph: Graph, today: date) -> list[Insight]:
    centers = {node.id: node for node in graph.nodes if rule.nodes.matches(node, today)}
    around = {node.id: node for node in graph.nodes if rule.neighbors.matches(node, today)}
    links: dict[str, dict[str, Node]] = defaultdict(dict)
    for edge in graph.edges:
        if edge.source_id == edge.target_id or rule.relation and edge.label.casefold() != rule.relation.casefold():
            continue
        for first, second in ((edge.source_id, edge.target_id), (edge.target_id, edge.source_id)):
            if first in centers and second in around:
                links[first][second] = around[second]
    return [_insight(rule, [centers[key], *found.values()]) for key, found in links.items() if len(found) >= rule.minimum]


def _same(rule: Rule, graph: Graph, today: date) -> list[Insight]:
    groups: dict[tuple[str, ...], list[Node]] = defaultdict(list)
    for node in graph.nodes:
        if rule.nodes.matches(node, today):
            values = tuple(value_of(node, name).casefold() for name in rule.same)
            if all(values):
                groups[values].append(node)
    return [_insight(rule, nodes, ", ".join(value_of(nodes[0], name) for name in rule.same))
            for nodes in groups.values() if _different(rule, nodes) >= rule.minimum]


def _different(rule: Rule, nodes: list[Node]) -> int:
    # I count different values instead of nodes, because subdomains share the registration of their domain.
    return len({value_of(node, rule.distinct).casefold() or node.id for node in nodes} if rule.distinct else nodes)


def check_graph(graph: Graph, rules: list[Rule], today: date | None = None) -> list[Insight]:
    today = today or datetime.now(UTC).date()
    found: list[Insight] = []
    for rule in rules:
        if rule.kind == "linked":
            found += _linked(rule, graph, today)
        elif rule.kind == "same":
            found += _same(rule, graph, today)
        else:
            nodes = [node for node in graph.nodes if rule.nodes.matches(node, today)]
            if len(nodes) >= rule.minimum:
                found.append(_insight(rule, nodes))
    # I drop equal groups seen from both ends of a link.
    unique = {(insight.rule.identifier, frozenset(insight.node_ids)): insight for insight in reversed(found)}
    return sorted(unique.values(), key=lambda item: (SEVERITIES.index(item.rule.severity), item.rule.identifier, item.labels))
