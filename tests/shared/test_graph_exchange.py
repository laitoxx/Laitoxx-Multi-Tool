from __future__ import annotations

import pytest

from laitoxx.core.localization.i18n import TRANSLATIONS
from laitoxx.shared.graph import exchange
from laitoxx.shared.graph.exchange import (
    GraphFormatError,
    export_graph,
    from_xml,
    guess_type,
    load_graph,
    to_gexf,
    to_graphml,
)
from laitoxx.shared.graph.model import Edge, Graph, Node

YED = """<?xml version="1.0"?><graphml xmlns="http://graphml.graphdrawing.org/xmlns" xmlns:y="http://www.yworks.com/xml/graphml">
<key id="d0" for="node" yfiles.type="nodegraphics"/><key id="d1" for="edge" attr.name="weight"><default>1</default></key>
<graph edgedefault="undirected"><node id="n0::1"><data key="d0"><y:ShapeNode><y:NodeLabel>example.com</y:NodeLabel></y:ShapeNode></data></node>
<node id="n 2"/><edge source="n0::1" target="n 2"/><edge source="n0::1" target="missing"/></graph></graphml>"""

SPIDERFOOT = """<gexf xmlns="http://www.gexf.net/1.2draft" version="1.2"><graph defaultedgetype="directed">
<attributes class="node"><attribute id="0" title="type" type="string"/><attribute id="1" title="module" type="string"/></attributes>
<nodes><node id="1" label="8.8.8.8"><attvalues><attvalue for="0" value="IP_ADDRESS"/><attvalue for="1" value="sfp_dns"/></attvalues></node>
<node id="2" label="ann@example.com"/></nodes><edges><edge id="0" source="1" target="2"/></edges></graph></gexf>"""


def sample() -> Graph:
    graph = Graph("Case <1> & co")
    first, second = Node.from_type("example.com", "Website"), Node.from_type('Анна "A" <b>\x00', "Person")
    first.metadata = {"registrar": "X & Y", "weird name": "a\nb", "number": 5}
    first.valid_from, first.description = "2020-01-01", "line 1\nline 2"
    for node in (first, second):
        graph.add_node(node)
    graph.add_edge(Edge(first.id, second.id, "owner", "Owns", {"provenance": "test"}, "==>"))
    graph.add_edge(Edge(first.id, second.id, "second link"))
    return graph


@pytest.mark.parametrize("writer", [to_graphml, to_gexf])
def test_round_trip(writer):
    graph = sample()
    copy = from_xml(writer(graph), "copy")
    assert [node.id for node in copy.nodes] == [node.id for node in graph.nodes]
    first, second = copy.nodes
    assert (first.label, first.node_type, first.description, first.valid_from) == ("example.com", "Website", "line 1\nline 2", "2020-01-01")
    assert first.metadata == {"registrar": "X & Y", "weird name": "a\nb", "number": "5"}
    assert first.mermaid_style == graph.nodes[0].mermaid_style and first.mermaid_shape == graph.nodes[0].mermaid_shape
    assert second.label == 'Анна "A" <b>'
    assert [(edge.label, edge.edge_type, edge.mermaid_line) for edge in copy.edges] == [("owner", "Owns", "==>"), ("second link", "Connected", "-->")]
    assert copy.edges[0].metadata == {"provenance": "test"}


def test_file_of_yed():
    graph = from_xml(YED.encode())
    first, second = graph.nodes
    assert (first.label, first.node_type, second.label) == ("example.com", "Website", "n 2")
    assert all(node.id.isalnum() for node in graph.nodes)
    assert len(graph.edges) == 1 and graph.edges[0].mermaid_line == "---" and graph.edges[0].metadata == {"weight": "1"}


def test_file_of_spiderfoot():
    first, second = from_xml(SPIDERFOOT.encode()).nodes
    assert (first.node_type, second.node_type) == ("IP", "Email")
    assert first.metadata == {"type": "IP_ADDRESS", "module": "sfp_dns"}


@pytest.mark.parametrize(("data", "reason"), [
    (b'<!DOCTYPE a [<!ENTITY x "y">]><graphml/>', "ge_import_unsafe"),
    ('<?xml version="1.0" encoding="utf-16"?><!DOCTYPE a><graphml/>'.encode("utf-16"), "ge_import_unsafe"),
    (b"<graphml>", "ge_import_broken"),
    (b"\x00\x01", "ge_import_broken"),
    (b"<svg/>", "ge_import_unknown"),
    (b"<graphml/>", "ge_import_empty"),
])
def test_bad_files_are_refused(data, reason):
    with pytest.raises(GraphFormatError) as error:
        from_xml(data)
    assert str(error.value) == reason
    assert all(reason in catalog for catalog in TRANSLATIONS.values())


def test_size_limit(monkeypatch):
    monkeypatch.setattr(exchange, "MAX_NODES", 1)
    with pytest.raises(GraphFormatError):
        from_xml(to_gexf(sample()))


def test_style_from_a_foreign_file_is_checked():
    graph = sample()
    graph.nodes[0].mermaid_style = 'fill:#fff"]; click x'
    graph.nodes[1].mermaid_shape = "javascript"
    copy = from_xml(to_graphml(graph))
    assert copy.nodes[0].mermaid_style == Node.from_type("", "Website").mermaid_style
    assert copy.nodes[1].mermaid_shape == Node.from_type("", "Person").mermaid_shape


def test_files_on_disk(tmp_path):
    graph = sample()
    for name in ("a.graphml", "b.GEXF"):
        export_graph(graph, str(tmp_path / name))
        assert len(load_graph(str(tmp_path / name)).nodes) == 2
    graph.save_json(str(tmp_path / "c.json"))
    assert load_graph(str(tmp_path / "c.json")).name == graph.name


@pytest.mark.parametrize(("label", "kind"), [
    ("8.8.8.8", "IP"), ("https://a.test/x", "URL"), ("ann@example.com", "Email"), ("+442079460958", "Phone"), ("AS15169", "ASN"),
    ("mail.example.com", "Website"), ("John Smith", "Custom"), ("v1.2", "Custom"),
])
def test_type_is_guessed_from_the_label(label, kind):
    assert guess_type(label) == kind
