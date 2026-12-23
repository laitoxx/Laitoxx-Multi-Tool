from __future__ import annotations

import json
from datetime import date

import pytest

from laitoxx.core.localization.i18n import TRANSLATIONS
from laitoxx.core.settings.paths import BUNDLED_GRAPH_RULES_FILE
from laitoxx.shared.graph.model import Edge, Graph, Node
from laitoxx.shared.graph.rules import RuleError, check_graph, load_rules, parse_rule

TODAY = date(2026, 6, 15)
BUILTIN = load_rules(BUNDLED_GRAPH_RULES_FILE)[0]


def build(nodes, links=()) -> Graph:
    graph = Graph(name="Case")
    known = {}
    for label, kind, metadata in nodes:
        node = known[label] = Node.from_type(label, kind)
        node.metadata = metadata
        graph.add_node(node)
    for source, target, relation in links:
        graph.add_edge(Edge(known[source].id, known[target].id, label=relation))
    return graph


def check(graph: Graph, rules=BUILTIN) -> dict[str, set[str]]:
    return {item.rule.identifier: set(item.labels) for item in check_graph(graph, rules, TODAY)}


def test_builtin_rules_have_texts():
    assert len(BUILTIN) == len({rule.identifier for rule in BUILTIN}) == 13
    for language, texts in TRANSLATIONS.items():
        for rule in BUILTIN:
            assert texts[f"gr_title_{rule.identifier}"] and texts[f"gr_advice_{rule.identifier}"], language


def test_infrastructure():
    found = check(build([
        ("10.0.0.1:3389", "Service", {}), ("10.0.0.1:443", "Service", {}), ("10.0.0.1:13306", "Service", {}),
        ("CVE-2024-1234", "Vulnerability", {}), ("staging.example.com", "Website", {}), ("developer.example.com", "Website", {}),
        ("dev.com", "Website", {}), ("example.com", "Website", {}),
    ]))
    assert found == {
        "remote_access_port": {"10.0.0.1:3389"}, "known_vulnerability": {"CVE-2024-1234"}, "service_host": {"staging.example.com"}}


def test_dates():
    found = check(build([
        ("new.test", "Website", {"registered": "2026-05-01"}), ("old.test", "Website", {"registered": "2020-05-01"}),
        ("future.test", "Website", {"registered": "2027-01-01"}), ("broken.test", "Website", {"registered": "soon", "expires": 5}),
        ("ends.test", "Website", {"expires": "2026-07-01"}), ("ended.test", "Domain", {"expires": "2026-01-01"}),
        ("later.test", "Domain", {"expires": "2027-07-01"}),
    ]))
    assert found == {"young_domain": {"new.test"}, "domain_expires": {"ends.test", "ended.test"}}


def test_subdomains_are_not_separate_registrations():
    facts = {"registered": "2020-01-02", "registrar": "Registrar", "registered_domain": "a.test"}
    nodes = [("a.test", "Website", facts), ("www.a.test", "Website", facts)]
    assert check(build(nodes)) == {}
    nodes.append(("b.test", "Website", facts | {"registered_domain": "b.test", "registrar": "REGISTRAR"}))
    assert check(build(nodes)) == {"registered_together": {"a.test", "www.a.test", "b.test"}}


def test_links():
    sites = [(f"{name}.test", "Website", {}) for name in "abc"]
    address = ("192.0.2.1", "IP", {})
    assert check(build([address, *sites], [(site[0], "192.0.2.1", "resolves to") for site in sites])) == {
        "shared_address": {"192.0.2.1", "a.test", "b.test", "c.test"}}
    assert check(build([address, *sites], [(site[0], "192.0.2.1", "mentions") for site in sites])) == {}
    # I repeat one link to make sure that the rule counts neighbors and not edges.
    assert check(build([address, sites[0]], [("a.test", "192.0.2.1", "resolves to")] * 3)) == {}


def test_people_and_accounts():
    found = check(build([
        ("ann@example.com", "Email", {}), ("Ann", "Person", {}), ("Bob", "Person", {}),
        ("GitHub", "SocialAccount", {"email": "x@example.com", "name": "Ann B"}),
        ("GitLab", "SocialAccount", {"email": "X@example.com", "name": "ann b"}), ("Habr", "SocialAccount", {"email": "", "name": ""}),
        ("https://ann.test/", "URL", {}),
    ], [("Ann", "ann@example.com", "uses"), ("ann@example.com", "Bob", "uses"),
        ("GitHub", "https://ann.test/", "public profile link"), ("GitLab", "https://ann.test/", "public profile link")]))
    assert found == {
        "contact_of_several_people": {"ann@example.com", "Ann", "Bob"}, "same_public_email": {"GitHub", "GitLab"},
        "same_display_name": {"GitHub", "GitLab"}, "same_published_link": {"https://ann.test/", "GitHub", "GitLab"}}


def test_order_and_mutual_links():
    rules = [parse_rule({"id": "pair", "title": "Pair", "kind": "linked", "minimum": 1, "nodes": {"types": ["Person"]},
                         "neighbors": {"types": ["Person"]}}),
             parse_rule({"id": "ann", "title": "Ann", "severity": "high", "nodes": {"label": "^ann$"}})]
    found = check_graph(build([("Ann", "Person", {}), ("Bob", "Person", {})], [("Ann", "Bob", "knows"), ("Bob", "Ann", "knows")]), rules)
    assert [item.rule.identifier for item in found] == ["ann", "pair"]


@pytest.mark.parametrize("change", [
    {"id": "Bad id"}, {"title": ""}, {"kind": "other"}, {"severity": "critical"}, {"minimum": 0}, {"minimum": True}, {"color": "red"},
    {"nodes": {"types": ["Unknown"]}}, {"nodes": {"types": "IP"}}, {"nodes": {"label": "("}}, {"nodes": {"fields": {"a": 1}}},
    {"nodes": {"younger_than_days": {"a": "x"}}}, {"nodes": []}, {"kind": "same"}, {"same": ["a"]}, {"distinct": "a"}, {"advice": 1},
])
def test_wrong_rules_are_refused(change):
    with pytest.raises(RuleError):
        parse_rule({"id": "mine", "title": "Mine"} | change)


def test_wrong_file_does_not_disable_the_others(tmp_path):
    (tmp_path / "a.json").write_text("{", encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps([
        {"id": "mine", "title": "Mine"}, {"id": "mine", "title": "Again"}, {"id": "young_domain", "title": "Taken"}, 5]), encoding="utf-8")
    rules, problems = load_rules(BUNDLED_GRAPH_RULES_FILE, tmp_path)
    assert [rule.title for rule in rules if not rule.builtin] == ["Mine"]
    assert len(problems) == 4 and problems[0].startswith("a.json")
    assert load_rules(BUNDLED_GRAPH_RULES_FILE, tmp_path / "none")[1] == []
