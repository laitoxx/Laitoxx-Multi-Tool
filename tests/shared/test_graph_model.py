from __future__ import annotations

import pytest

from laitoxx.shared.graph.mermaid import generate_mermaid
from laitoxx.shared.graph.model import Edge, Graph, Node


def _node(node_id, label=None, **fields):
    node = Node(label or node_id, **fields)
    node.id = node_id
    return node


def _edge(edge_id, source, target, **fields):
    edge = Edge(source, target, **fields)
    edge.id = edge_id
    return edge


@pytest.fixture
def graph():
    result = Graph("case", "LR")
    for node_id in ("A", "B", "C"):
        result.add_node(_node(node_id))
    return result


def test_add_node_ignores_duplicate_ids(graph):
    graph.add_node(_node("A", "other"))
    assert [node.label for node in graph.nodes] == ["A", "B", "C"]


def test_add_edge_requires_both_endpoints(graph):
    assert graph.add_edge(_edge("E1", "A", "B"))
    assert not graph.add_edge(_edge("E2", "A", "missing"))
    assert [edge.id for edge in graph.edges] == ["E1"]


def test_remove_node_drops_incident_edges(graph):
    graph.add_edge(_edge("E1", "A", "B"))
    graph.add_edge(_edge("E2", "B", "C"))
    graph.add_edge(_edge("E3", "A", "C"))
    graph.remove_node("B")
    assert [node.id for node in graph.nodes] == ["A", "C"]
    assert [edge.id for edge in graph.edges] == ["E3"]
    assert graph.get_edge("E1") is None


def test_unknown_node_type_uses_custom_defaults():
    unknown = Node.from_type("x", "NoSuchType")
    custom = Node.from_type("x", "Custom")
    assert (unknown.mermaid_shape, unknown.mermaid_style) == (custom.mermaid_shape, custom.mermaid_style)
    assert unknown.node_type == "NoSuchType"


def test_json_round_trip(graph, tmp_path):
    graph.nodes[0].metadata = {"source": "\u0442\u0435\u0441\u0442"}
    graph.nodes[0].valid_from = "2024-01-01"
    graph.add_edge(_edge("E1", "A", "B", label="knows", metadata={"weight": "2"}))
    path = tmp_path / "graph.json"
    graph.save_json(str(path))
    loaded = Graph.load_json(str(path))
    assert loaded.to_dict() == graph.to_dict()


def test_merge_nodes_combines_attributes_and_edges(graph):
    primary, duplicate = graph.get_node("A"), graph.get_node("B")
    primary.metadata, primary.description = {"src": "x", "count": 1}, "first"
    primary.valid_from, primary.valid_to = "2020-01-01", "2021-01-01"
    duplicate.metadata, duplicate.description = {"src": "y, x", "extra": "1", "count": 2}, "second"
    duplicate.valid_from, duplicate.valid_to = "2019-01-01", "2022-01-01"
    graph.add_edge(_edge("E1", "A", "C", label="knows", metadata={"seen": "1"}))
    graph.add_edge(_edge("E2", "B", "C", label="knows", metadata={"seen": "2"}))
    graph.add_edge(_edge("E3", "A", "B", label="self"))
    graph.add_edge(_edge("E4", "C", "B", label="back"))

    graph.merge_nodes("A", ["B", "missing", "A"])

    assert [node.id for node in graph.nodes] == ["A", "C"]
    assert primary.metadata == {"src": "x, y", "count": "1, 2", "extra": "1"}
    assert primary.description == "first | second"
    assert (primary.valid_from, primary.valid_to) == ("2019-01-01", "2022-01-01")
    edges = {edge.id: edge for edge in graph.edges}
    assert set(edges) == {"E1", "E4"}
    assert edges["E1"].metadata == {"seen": "1, 2"}
    assert (edges["E4"].source_id, edges["E4"].target_id) == ("C", "A")


def test_merge_nodes_requires_primary(graph):
    with pytest.raises(ValueError):
        graph.merge_nodes("missing", ["A"])


def test_mermaid_output_quotes_and_styles(graph):
    graph.get_node("A").label = 'He said "hi"'
    graph.get_node("B").mermaid_style = "fill:#fff"
    graph.add_edge(_edge("E1", "A", "B", label="a|b", mermaid_style="stroke:red"))
    graph.add_edge(_edge("E2", "B", "C"))
    lines = generate_mermaid(graph).splitlines()
    assert lines[0] == "graph LR"
    assert any(line.strip().startswith("A") and "\"He said 'hi'\"" in line for line in lines)
    assert "    style B fill:#fff" in lines
    assert "    A -->|a/b| B" in lines
    assert "    B --> C" in lines
    assert lines[-1] == "    linkStyle 0 stroke:red"
