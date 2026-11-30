from __future__ import annotations

import json
import tempfile
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from PIL import Image

from laitoxx.features.osint.intelligence.identity import (
    AccountProfile,
    avatar_fingerprint,
    correlate_many,
    correlate_profiles,
)
from laitoxx.features.osint.username_osint.profile_evidence import extract_profile_evidence
from laitoxx.shared.graph.model import Graph, Node
from laitoxx.shared.graph.relationship_suggestions import apply_suggestions, suggest_relationships
from laitoxx.shared.identifiers import ton_address, ton_friendly, web_url


def graph_rules():
    graph = Graph()
    specs = [
        ("ann", "Username"),
        ("@joann", "SocialAccount"),
        ("GitHub", "SocialAccount"),
        ("a@пример.рф", "Email"),
        ("https://xn--e1afmkfd.xn--p1ai/", "Website"),
        ("api.example.org", "Domain"),
        ("example.org", "Domain"),
        ("evilexample.org", "Website"),
        ("https://example.org/user?id=1", "URL"),
        ("https://example.org/user?id=2", "URL"),
    ]
    for label, kind in specs:
        graph.add_node(Node.from_type(label, kind))
    graph.nodes[2].metadata = {"profile_url": "https://github.com/ann"}
    pairs = {(r.source_id, r.target_id, r.label) for r in suggest_relationships(graph)}
    assert (graph.nodes[0].id, graph.nodes[1].id, "same handle") not in pairs
    assert (graph.nodes[0].id, graph.nodes[2].id, "same handle") in pairs
    assert (graph.nodes[3].id, graph.nodes[4].id, "uses domain") in pairs
    assert (graph.nodes[5].id, graph.nodes[6].id, "subdomain of") in pairs
    assert not any(src == graph.nodes[7].id for src, _, _ in pairs)
    assert not any(label == "same identifier" for _, _, label in pairs)
    linked = Node(label="GitLab", node_type="SocialAccount", metadata={"profile_url": "https://gitlab.com/ann"})
    graph.add_node(linked)
    graph.nodes[2].metadata["profile_links"] = "https://gitlab.com/ann"
    assert any(
        row.label == "public profile link" and row.target_id == linked.id for row in suggest_relationships(graph)
    )
    candidates = suggest_relationships(graph)
    assert apply_suggestions(graph, candidates) == len(candidates)
    assert apply_suggestions(graph, candidates) == 0
    assert suggest_relationships(graph) == []
    graph.nodes[0].valid_from = "2026-01-01"
    graph.nodes[2].valid_to = "2025-01-01"
    graph.edges.clear()
    assert not any(row.label == "same handle" and row.target_id == graph.nodes[2].id for row in suggest_relationships(graph))
    graph.nodes[0].label = "@"
    assert not any(row.label == "same handle" for row in suggest_relationships(graph))
    raw = "0:" + "a" * 64
    assert ton_address(ton_friendly(raw)) == ton_address(ton_friendly(raw, bounceable=False)) == raw
    assert not ton_address(ton_friendly(raw)[:-1] + "!")
    assert web_url("https://example.org/User?utm_source=x&id=7") == "https://example.org/User?id=7"
    assert web_url("https://example.org/user?id=1") != web_url("https://example.org/user?id=2")
    assert web_url("https://example.org:80/user") != web_url("https://example.org/user")
    large = Graph()
    large.nodes = [Node(label=f"user{i}", node_type="Username") for i in range(6000)]
    start = perf_counter()
    assert suggest_relationships(large) == []
    elapsed = perf_counter() - start
    assert elapsed < 4, elapsed
    print(f"PASS graph exact rules, idempotency, temporal bounds; 6000 nodes in {elapsed:.3f}s")


def identity_rules():
    first = AccountProfile("ann", "GitHub", avatar_hash="0" * 16, profile_url="https://github.com/ann")
    second = AccountProfile("ann", "GitLab", avatar_hash="0" * 16, profile_url="https://gitlab.com/ann")
    assert correlate_profiles(first, second)["verdict"] == "insufficient_evidence"
    first = replace(first, avatar_hash="a5" * 8, links=("https://gitlab.com/ann",))
    second = replace(second, avatar_hash="a5" * 8)
    assert correlate_profiles(first, second)["verdict"] == "possible_public_association"
    second = replace(second, links=("https://github.com/ann",))
    assert correlate_profiles(first, second)["verdict"] == "strong_public_association"
    without_links = replace(first, links=())
    assert correlate_profiles(without_links, replace(second, links=()))["verdict"] == "insufficient_evidence"
    results = correlate_many([first, second, replace(second, platform="third")])
    assert not any(s["kind"] == "avatar" for row in results for s in row["signals"])
    conflict = correlate_profiles(replace(first, account_id="1"), replace(first, account_id="2"))
    assert conflict["conflicts"] and conflict["verdict"] == "insufficient_evidence"
    assert correlate_many([first, second], cancelled=lambda: True) == []
    empty = correlate_profiles(AccountProfile(""), AccountProfile(""))
    assert empty["score"] == 0
    roots = correlate_profiles(
        replace(first, links=("https://google.com/",)), replace(second, links=("https://google.com/",))
    )
    assert not any(s["kind"] == "shared_links" for s in roots["signals"])
    corrupt = correlate_profiles(replace(first, avatar_hash="invalid"), second)
    assert corrupt["score"] >= 0
    with tempfile.TemporaryDirectory() as directory:
        file = Path(directory) / "blank.png"
        Image.new("RGB", (64, 64), "white").save(file)
        fingerprint = avatar_fingerprint(str(file))
        assert (
            correlate_profiles(
                replace(first, avatar_hash=fingerprint["dhash"], links=()),
                replace(second, avatar_hash=fingerprint["dhash"], links=()),
            )["score"]
            == 8
        )
    many = [AccountProfile("ann", f"site{i}", profile_url=f"https://site{i}.example/ann") for i in range(300)]
    many[-1] = replace(many[-1], links=(many[-2].profile_url,))
    many[-2] = replace(many[-2], links=(many[-1].profile_url,))
    limited = correlate_many(many, max_comparisons=20)
    assert len(limited) == 20 and limited[0]["verdict"] == "strong_public_association"
    assert limited[0]["coverage"]["truncated"]
    print("PASS identity weak clues, reciprocal links, stock/invalid avatars, conflicts and bounded comparison")


def profile_extraction():
    api = {
        "login": "Ann",
        "id": 7,
        "name": "Ann Example",
        "bio": "Public bio",
        "avatar_url": "https://avatars.example/7",
        "blog": "https://gitlab.com/ann",
    }
    result = extract_profile_evidence(
        json.dumps(api), "https://api.github.com/users/ann", "https://github.com/ann", "ann", "GitHub"
    )
    assert result["observed_username"] == "Ann" and result["account_id"] == "7"
    assert result["profile_links"] == ["https://gitlab.com/ann"]
    wrong = extract_profile_evidence(
        json.dumps(api), "https://api.github.com/users/ann", "https://github.com/ann", "joann", "GitHub"
    )
    assert not wrong["profile_evidence"]
    body = """<a href="https://gitlab.com/ann">Navigation</a><meta property="og:image" content="logo.png">
      <a rel="me" href="https://example.org/Ann?utm_campaign=x">me</a>"""
    page = extract_profile_evidence(body, "https://github.com/ann", "https://github.com/ann", "ann", "GitHub")
    assert page["profile_links"] == ["https://example.org/Ann"] and not page["identity_avatar_url"]
    body = (
        '<script type="application/ld+json">'
        + json.dumps(
            {"@type": "Person", "url": "https://example.org/ann", "name": "Ann", "sameAs": ["https://github.com/ann"]}
        )
        + "</script>"
    )
    page = extract_profile_evidence(body, "https://example.org/ann", "https://example.org/ann", "ann", "custom")
    assert page["display_name"] == "Ann" and page["profile_links"] == ["https://github.com/ann"]
    print("PASS API attribution, JSON-LD identity URL, rel=me, navigation and artwork exclusions")


if __name__ == "__main__":
    graph_rules()
    identity_rules()
    profile_extraction()
