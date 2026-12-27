from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from laitoxx.shared import identifiers as ident
from laitoxx.shared.graph.model import Edge, Graph, Node

Cancelled = Callable[[], bool]

HOST_TYPES = frozenset({"Website", "Domain", "URL"})


class TransformError(ValueError):
    # I carry a translation key, so the interface explains the refusal in the language of the user.
    pass


@dataclass(frozen=True)
class Found:
    label: str
    node_type: str
    relation: str
    edge_type: str = "RelatedTo"
    description: str = ""
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class TransformResult:
    items: list[Found] = field(default_factory=list)
    facts: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Transform:
    identifier: str
    value: Callable[[Node], str]
    run: Callable[[str, Cancelled], TransformResult]
    offline: bool = False


def host_value(node: Node) -> str:
    host = ident.hostname(node.label) if node.node_type in HOST_TYPES else ""
    return "" if not host or "." not in host or ident.ip_address(host) else host


def of_type(node_type: str, normalize: Callable[[str], str]) -> Callable[[Node], str]:
    return lambda node: normalize(node.label) if node.node_type == node_type else ""


def username_value(node: Node) -> str:
    if node.node_type not in {"Username", "SocialAccount", "TelegramProfile", "AltAccount"}:
        return ""
    metadata = node.metadata
    known = metadata.get("username") or metadata.get("handle") or ident.profile_handle(str(metadata.get("url") or ""))
    if known:
        return ident.handle(str(known))
    return ident.handle(node.label) if node.node_type != "SocialAccount" else ""


def _identity(node_type: str, label: str, metadata: dict) -> tuple[str, str]:
    # I compare accounts by address, because one site may hold many accounts under the same node title.
    if node_type == "SocialAccount":
        address = ident.web_url(str(metadata.get("profile_url") or metadata.get("url") or ""))
        return "account", address or label.casefold()
    if node_type in {"Website", "Domain"}:
        return "host", ident.hostname(label) or label.casefold()
    normalize = {"IP": ident.ip_address, "Email": ident.email, "URL": ident.web_url, "Phone": ident.phone, "Username": ident.handle}
    return node_type, normalize.get(node_type, str.casefold)(label) or label.casefold()


def apply_result(graph: Graph, source: Node, items: list[Found], facts: dict[str, str], transform: str) -> tuple[int, int]:
    # I connect existing nodes instead of making duplicates; the number of new nodes and new edges is returned.
    known = {_identity(node.node_type, node.label, node.metadata): node for node in graph.nodes}
    edges = {(edge.source_id, edge.target_id, edge.label) for edge in graph.edges}
    nodes_before, edges_before = len(graph.nodes), len(graph.edges)
    source.metadata.update({key: value for key, value in facts.items() if value})
    for item in items:
        key = _identity(item.node_type, item.label, item.metadata)
        target = known.get(key)
        if target is None:
            target = known[key] = Node.from_type(item.label, item.node_type)
            target.description = item.description
            target.metadata = {name: value for name, value in item.metadata.items() if value}
            graph.add_node(target)
        if target is source or (source.id, target.id, item.relation) in edges:
            continue
        edges.add((source.id, target.id, item.relation))
        graph.add_edge(Edge(source.id, target.id, label=item.relation, edge_type=item.edge_type, metadata={"provenance": transform}))
    return len(graph.nodes) - nodes_before, len(graph.edges) - edges_before
