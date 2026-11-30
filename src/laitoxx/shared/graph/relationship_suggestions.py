from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from laitoxx.shared import identifiers as ident
from laitoxx.shared.graph.model import Edge, Graph, Node


@dataclass(frozen=True)
class RelationshipSuggestion:
    source_id: str
    target_id: str
    label: str
    edge_type: str
    confidence: float
    reason: str


def _domain(node: Node) -> str:
    if node.node_type == "Email":
        value = ident.email(node.label)
        return value.rsplit("@", 1)[-1] if value else ""
    return ident.hostname(node.label) if node.node_type in {"Website", "Domain", "URL"} else ""


def _account_handle(node: Node) -> str:
    explicit = node.metadata.get("username") or node.metadata.get("handle")
    if explicit:
        return ident.handle(explicit)
    for value in (node.metadata.get("profile_url"), node.metadata.get("url"), node.label):
        if value and (result := ident.profile_handle(value)):
            return result
    return ident.handle(node.label) if node.label.startswith("@") else ""


def _identifier(node, normalize):
    value = normalize(node.label)
    if value or node.node_type != "TONWallet":
        return value
    for key in ("canonical_address", "wallet_address", "address", "tongue_id"):
        raw = str(node.metadata.get(key) or "").removeprefix("wallet:")
        if value := ident.ton_address(raw):
            return value
    return ""


def _overlap(first: Node, second: Node) -> bool:
    for start, end in ((first.valid_from, second.valid_to), (second.valid_from, first.valid_to)):
        if start and end:
            try:
                if datetime.fromisoformat(start) > datetime.fromisoformat(end):
                    return False
            except (ValueError, TypeError):
                pass
    return True


def suggest_relationships(graph: Graph, limit: int = 5000) -> list[RelationshipSuggestion]:

    existing = {(e.source_id, e.target_id, e.label) for e in graph.edges}
    suggestions = {}
    domains, accounts, identifiers = defaultdict(list), defaultdict(list), defaultdict(list)
    profile_urls = defaultdict(list)
    normalizers = {
        "Email": ident.email,
        "Phone": ident.phone,
        "IP": ident.ip_address,
        "URL": ident.web_url,
        "TONWallet": ident.ton_address,
    }
    node_domains = {id(node): _domain(node) for node in graph.nodes if node.node_type in {"Website", "Domain"}}
    node_identifiers = {id(node): _identifier(node, normalizers[node.node_type])
                        for node in graph.nodes if node.node_type in normalizers}
    for node in graph.nodes:
        if node.node_type in {"SocialAccount", "TelegramProfile"}:
            url = ident.web_url(node.metadata.get("profile_url") or node.metadata.get("url") or "")
            if url:
                profile_urls[url].append(node)
        if node.node_type in {"Website", "Domain"} and (domain := node_domains[id(node)]):
            domains[domain].append(node)
        if node.node_type in {"SocialAccount", "TelegramProfile"} and (username := _account_handle(node)):
            accounts[username].append(node)
        normalize = normalizers.get(node.node_type)
        if normalize and (value := node_identifiers[id(node)]):
            identifiers[node.node_type, value].append(node)

    def add(source, target, label, confidence, reason):
        key = source.id, target.id, label
        if (
            source.id != target.id
            and key not in existing
            and len(suggestions) < max(0, limit)
            and _overlap(source, target)
        ):
            suggestions[key] = RelationshipSuggestion(source.id, target.id, label, "RelatedTo", confidence, reason)

    for source in graph.nodes:
        if source.node_type in {"SocialAccount", "TelegramProfile"}:
            links = str(source.metadata.get("profile_links") or "").split("; ")
            for link in links:
                url = ident.web_url(link)
                for target in profile_urls.get(url, ()):
                    add(
                        source,
                        target,
                        "public profile link",
                        0.85,
                        f"Attributed outbound profile link: {url}; association is not personal identity",
                    )
        if source.node_type == "Email":
            email = node_identifiers[id(source)]
            domain = email.rsplit("@", 1)[-1] if email else ""
        else:
            domain = node_domains.get(id(source))
            if domain is None:
                domain = _domain(source)
        if domain and source.node_type in {"Email", "URL"}:
            for target in domains.get(domain, ()):
                add(source, target, "uses domain", 0.98, f"Exact normalized hostname: {domain}; no ownership claim")
        if domain and source.node_type in {"Website", "Domain"}:
            parts = domain.split(".")
            for index in range(1, len(parts) - 1):
                for target in domains.get(".".join(parts[index:]), ()):
                    add(source, target, "subdomain of", 0.99, f"DNS label boundary match: {domain}")
        if source.node_type == "Username" and (username := ident.handle(source.label)):
            for target in accounts.get(username, ()):
                add(
                    source,
                    target,
                    "same handle",
                    0.55,
                    f"Exact account handle: {username}; shared handle does not establish identity",
                )
        normalize = normalizers.get(source.node_type)
        if normalize and (value := node_identifiers[id(source)]):
            for target in identifiers.get((source.node_type, value), ()):
                if source.id < target.id:
                    add(source, target, "same identifier", 0.99, f"Exact normalized {source.node_type}: {value}")
        for key, kind in (
            ("email", "Email"),
            ("phone", "Phone"),
            ("ip", "IP"),
            ("url", "URL"),
            ("profile_url", "URL"),
            ("wallet_address", "TONWallet"),
        ):
            value = normalizers[kind](source.metadata.get(key, ""))
            if value:
                for target in identifiers.get((kind, value), ()):
                    add(
                        source,
                        target,
                        f"references {kind.lower()}",
                        0.85,
                        f"Metadata field {key} matches {value}; source metadata requires verification",
                    )
        if len(suggestions) >= max(0, limit):
            break
    return sorted(suggestions.values(), key=lambda row: (-row.confidence, row.source_id, row.target_id, row.label))


def apply_suggestions(graph: Graph, suggestions: list[RelationshipSuggestion]) -> int:
    existing = {(e.source_id, e.target_id, e.label) for e in graph.edges}
    valid = {n.id for n in graph.nodes}
    added = 0
    for item in suggestions:
        key = item.source_id, item.target_id, item.label
        if key in existing or item.source_id not in valid or item.target_id not in valid:
            continue
        if item.source_id == item.target_id:
            continue
        graph.edges.append(
            Edge(
                source_id=item.source_id,
                target_id=item.target_id,
                label=item.label,
                edge_type=item.edge_type,
                mermaid_line="-.->",
                metadata={
                    "confidence": f"{item.confidence:.2f}",
                    "reason": item.reason,
                    "provenance": "local identifier rules v2",
                    "status": "reviewed suggestion",
                },
            )
        )
        existing.add(key)
        added += 1
    return added
