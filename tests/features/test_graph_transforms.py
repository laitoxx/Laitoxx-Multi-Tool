from __future__ import annotations

import pytest

from laitoxx.app import transforms
from laitoxx.app.transforms import TRANSFORMS, Found, TransformError, apply_result, identity, network, transforms_for
from laitoxx.core.localization.i18n import TRANSLATIONS
from laitoxx.features.osint.username_osint.models import CheckResult
from laitoxx.features.web_audit.subdomain_discovery import OperationIssue, SubdomainDiscoveryReport, SubdomainRecord
from laitoxx.shared.graph.model import Edge, Graph, Node


def never() -> bool:
    return False


def offered(node_type: str, label: str, **metadata) -> dict[str, str]:
    node = Node.from_type(label, node_type)
    node.metadata = metadata
    return {transform.identifier: value for transform, value in transforms_for(node)}


def test_catalog_is_translated():
    names = [transform.identifier for transform in TRANSFORMS]
    assert len(names) == len(set(names))
    assert all(f"gt_{name}" in catalog for name in names for catalog in TRANSLATIONS.values())


def test_steps_fit_the_node():
    host = offered("Website", "https://WWW.Example.com/a")
    assert set(host) == {"subdomains", "dns_records", "registration", "certificate"}
    assert set(host.values()) == {"www.example.com"}
    assert "page_host" in offered("URL", "https://example.com/a")
    assert offered("URL", "http://8.8.8.8/a") == {"page_host": "https://8.8.8.8/a"}
    assert set(offered("IP", "8.8.8.8")) == {"reverse_dns", "network_owner", "open_ports"}
    assert offered("IP", "not an address") == offered("Custom", "example.com") == offered("Website", "localhost") == {}
    assert offered("Username", "@Ann")["public_accounts"] == "ann"
    assert offered("SocialAccount", "GitHub") == {}
    assert offered("SocialAccount", "GitHub", username="ann", profile_links="https://a.test/") == {
        "public_accounts": "ann", "published_links": "https://a.test/"}


def test_result_reuses_nodes_and_edges():
    graph = Graph()
    source, known = Node.from_type("example.com", "Website"), Node.from_type("Mail.Example.com", "Domain")
    graph.add_node(source)
    graph.add_node(known)
    items = [Found("mail.example.com", "Website", "subdomain"), Found("example.com", "Website", "subdomain"),
             Found("8.8.8.8", "IP", "resolves to", metadata={"a": "1", "b": ""})]
    assert apply_result(graph, source, items, {"registrar": "X", "empty": ""}, "test") == (1, 2)
    assert apply_result(graph, source, items, {}, "test") == (0, 0)
    assert source.metadata == {"registrar": "X"}
    assert {edge.target_id for edge in graph.edges} == {known.id, graph.nodes[2].id}
    assert graph.nodes[2].metadata == {"a": "1"} and graph.edges[0].metadata == {"provenance": "test"}


def test_accounts_of_one_site_stay_separate():
    graph = Graph()
    first = Node.from_type("GitHub", "SocialAccount")
    first.metadata = {"url": "https://github.com/ann"}
    source = Node.from_type("@bob", "Username")
    graph.add_node(first)
    graph.add_node(source)
    items = [Found("GitHub", "SocialAccount", "same username", metadata={"url": f"https://github.com/{name}"}) for name in ("ann", "bob")]
    assert apply_result(graph, source, items, {}, "test") == (1, 2)
    assert isinstance(graph.edges[0], Edge)


def test_dns_records(monkeypatch):
    answers = {"A": ["93.184.216.34"], "AAAA": [], "CNAME": ["Edge.example.net."], "MX": ["10 mx.example.com.", "0 ."], "NS": ["ns1.example.com."]}
    monkeypatch.setattr(network, "query_dns", lambda _host, kind, _timeout=8: answers[kind])
    items = network.dns_records("example.com", never).items
    assert [(item.label, item.relation) for item in items] == [
        ("93.184.216.34", "resolves to"), ("edge.example.net", "alias of"), ("mx.example.com", "mail server"), ("ns1.example.com", "name server")]


def test_subdomains_report_a_source_failure(monkeypatch):
    report = SubdomainDiscoveryReport("example.com", [SubdomainRecord("a.example.com", ["crt.sh"])])
    monkeypatch.setattr(network.subdomain_discovery, "discover_subdomains", lambda *_args: report)
    assert [item.label for item in network.subdomains("example.com", never).items] == ["a.example.com"]
    report.records, report.issues = [], [OperationIssue("crt.sh", "502")]
    with pytest.raises(ConnectionError):
        network.subdomains("example.com", never)


def test_ip_services(monkeypatch):
    monkeypatch.setattr(network, "_json", lambda _url: {
        "success": True, "city": "Oslo", "country": "Norway", "connection": {"asn": 1, "org": "Org", "isp": "Isp"},
        "ports": [22], "hostnames": ["A.example.com"], "vulns": ["CVE-2024-0001"]})
    owner = network.network_owner("8.8.8.8", never)
    assert [item.label for item in owner.items] == ["AS1", "Isp"] and owner.facts["location"] == "Oslo, Norway"
    assert [item.label for item in network.open_ports("8.8.8.8", never).items] == ["8.8.8.8:22", "a.example.com", "CVE-2024-0001"]
    for step in (network.reverse_dns, network.network_owner, network.open_ports):
        with pytest.raises(TransformError):
            step("192.168.0.1", never)


def test_certificate_ignores_a_local_filter(monkeypatch):
    profile = {"san": ["*.example.com", "example.com", "shop.test"], "issuer": {"organizationName": "Avast Web/Mail Shield"}, "not_after": "x"}
    monkeypatch.setattr(network.domain_intelligence, "_tls_profile", lambda _host: profile)
    result = network.certificate("example.com", never)
    assert [item.label for item in result.items] == ["shop.test"] and result.facts["certificate_issuer"] == ""


def test_email_steps(monkeypatch):
    items = identity.split_email("ann+shop@example.com", never).items
    assert [(item.label, item.node_type) for item in items] == [("example.com", "Website"), ("ann", "Username")]
    calls = []

    def lookup(address, kind, **options):
        calls.append((address, kind, options.get("source_ids"), options.get("registration", False)))
        row = {"source": "GitHub", "status": "found", "profiles": [{"url": "https://github.com/ann", "name": "Ann"}],
               "information": ["x"], "final_url": "", "url": "https://github.com/"}
        return {"results": [row, {**row, "status": "no_data"}, {**row, "source": "X", "profiles": []}]}

    monkeypatch.setattr(identity, "lookup_contacts", lookup)
    found = identity.email_registrations("ann@example.com", never).items
    assert [(item.label, item.metadata["username"]) for item in found] == [("GitHub", "ann"), ("X", "")]
    identity.email_sources("ann@example.com", never)
    assert calls == [("ann@example.com", "email", (), True), ("ann@example.com", "email", None, False)]


def test_accounts_use_only_public_api_sites(monkeypatch):
    seen = []

    class Checker:
        def __init__(self, sites):
            seen.extend(site.engine for site in sites)

        def check_username(self, username):
            return [CheckResult("Lichess", f"https://lichess.org/@/{username}", status="confirmed", profile_facts={"created": "2010-11-22"}),
                    CheckResult("Chess", "https://chess.com/", status="not_found")]

    monkeypatch.setattr(identity, "UsernameChecker", Checker)
    items = identity.public_accounts("ann", never).items
    assert set(seen) == {"public_api"}
    assert [item.label for item in items] == ["Lichess"] and items[0].metadata["created"] == "2010-11-22"


def test_offline_steps_do_not_open_connections(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("network request")

    monkeypatch.setattr(network, "query_dns", refuse)
    monkeypatch.setattr(network, "get_session", refuse)
    monkeypatch.setattr(identity, "lookup_contacts", refuse)
    values = {"page_host": "https://example.com/a", "split_email": "ann@example.com", "phone_plan": "+442079460958",
              "published_links": "https://a.test/; bad", "mentioned_entities": "see 8.8.8.8 and ann@example.com"}
    for transform in transforms.TRANSFORMS:
        if transform.offline:
            assert transform.run(values.pop(transform.identifier), never).items
    assert not values
