from __future__ import annotations

import re
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.parsers import expat

from laitoxx.shared import identifiers as ident
from laitoxx.shared.graph.model import (
    EDGE_LINE_TYPES,
    EDGE_TYPES,
    NODE_TYPE_DEFAULTS,
    SHAPE_ID_TO_TOKENS,
    Edge,
    Graph,
    Node,
)

MAX_BYTES = 50_000_000
MAX_NODES = 20_000
MAX_EDGES = 100_000

GRAPHML = "http://graphml.graphdrawing.org/xmlns"
# I write version 1.2, because older programs refuse 1.3 and Gephi reads both.
GEXF = "http://www.gexf.net/1.2draft"
VIZ = "http://www.gexf.net/1.2draft/viz"

_NODE_FIELDS = ("node_type", "description", "valid_from", "valid_to", "mermaid_shape", "mermaid_style")
_EDGE_FIELDS = ("edge_type", "valid_from", "valid_to", "mermaid_line", "mermaid_style")
_META = "meta."
_FORBIDDEN = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
_SAFE_ID = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
_STYLE = re.compile(r"[\w#:.,\s%-]{0,300}")
_COLOR = re.compile(r"fill:\s*#([0-9a-fA-F]{6})\b")


class GraphFormatError(ValueError):
    pass


def _clean(value) -> str:
    # I drop control characters, because XML does not allow them even in an escaped form.
    return _FORBIDDEN.sub("", str(value))


def _attributes(item: Node | Edge, fields: tuple[str, ...]) -> dict[str, str]:
    values = {name: _clean(getattr(item, name) or "") for name in fields}
    values |= {_META + _clean(name): _clean(value) for name, value in item.metadata.items()}
    return {name: value for name, value in values.items() if value}


def _columns(rows: list[dict[str, str]]) -> dict[str, str]:
    names = dict.fromkeys(name for row in rows for name in row)
    return {name: str(index) for index, name in enumerate(names)}


def _serialize(root: ET.Element) -> bytes:
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def to_graphml(graph: Graph) -> bytes:
    ET.register_namespace("", GRAPHML)
    root = ET.Element(f"{{{GRAPHML}}}graphml")
    groups = (("node", graph.nodes, _NODE_FIELDS), ("edge", graph.edges, _EDGE_FIELDS))
    prepared = []
    for kind, items, fields in groups:
        rows = [{"label": _clean(item.label)} | _attributes(item, fields) for item in items]
        columns = _columns(rows)
        for name, index in columns.items():
            ET.SubElement(root, f"{{{GRAPHML}}}key", {
                "id": f"{kind[0]}{index}", "for": kind, "attr.name": name, "attr.type": "string"})
        prepared.append((kind, items, rows, columns))
    body = ET.SubElement(root, f"{{{GRAPHML}}}graph", {"id": _clean(graph.name) or "graph", "edgedefault": "directed"})
    for kind, items, rows, columns in prepared:
        for item, row in zip(items, rows, strict=True):
            attributes = {"id": item.id} if kind == "node" else {"id": item.id, "source": item.source_id, "target": item.target_id}
            element = ET.SubElement(body, f"{{{GRAPHML}}}{kind}", attributes)
            for name, value in row.items():
                ET.SubElement(element, f"{{{GRAPHML}}}data", {"key": f"{kind[0]}{columns[name]}"}).text = value
    return _serialize(root)


def to_gexf(graph: Graph) -> bytes:
    ET.register_namespace("", GEXF)
    ET.register_namespace("viz", VIZ)
    root = ET.Element(f"{{{GEXF}}}gexf", {"version": "1.2"})
    meta = ET.SubElement(root, f"{{{GEXF}}}meta")
    ET.SubElement(meta, f"{{{GEXF}}}creator").text = "Laitoxx"
    ET.SubElement(meta, f"{{{GEXF}}}title").text = _clean(graph.name)
    body = ET.SubElement(root, f"{{{GEXF}}}graph", {"defaultedgetype": "directed", "mode": "static"})
    node_rows = [_attributes(node, _NODE_FIELDS) for node in graph.nodes]
    edge_rows = [_attributes(edge, _EDGE_FIELDS) for edge in graph.edges]
    columns = {}
    for kind, rows in (("node", node_rows), ("edge", edge_rows)):
        columns[kind] = _columns(rows)
        holder = ET.SubElement(body, f"{{{GEXF}}}attributes", {"class": kind})
        for name, index in columns[kind].items():
            ET.SubElement(holder, f"{{{GEXF}}}attribute", {"id": index, "title": name, "type": "string"})
    for kind, items, rows in (("node", graph.nodes, node_rows), ("edge", graph.edges, edge_rows)):
        holder = ET.SubElement(body, f"{{{GEXF}}}{kind}s")
        for item, row in zip(items, rows, strict=True):
            attributes = {"id": item.id, "label": _clean(item.label)}
            if kind == "edge":
                attributes |= {"source": item.source_id, "target": item.target_id}
            element = ET.SubElement(holder, f"{{{GEXF}}}{kind}", attributes)
            values = ET.SubElement(element, f"{{{GEXF}}}attvalues")
            for name, value in row.items():
                ET.SubElement(values, f"{{{GEXF}}}attvalue", {"for": columns[kind][name], "value": value})
            if kind == "node" and (color := _COLOR.search(item.mermaid_style)):
                red, green, blue = bytes.fromhex(color.group(1))
                ET.SubElement(element, f"{{{VIZ}}}color", {"r": str(red), "g": str(green), "b": str(blue)})
    return _serialize(root)


def _parse(data: bytes) -> ET.Element:
    if len(data) > MAX_BYTES:
        raise GraphFormatError("ge_import_too_large")

    def refuse(*_args) -> None:
        # I refuse document types: a graph does not need them, and they allow external and expanding entities.
        raise GraphFormatError("ge_import_unsafe")

    checker = expat.ParserCreate()
    checker.StartDoctypeDeclHandler = refuse
    try:
        checker.Parse(data, True)
        return ET.fromstring(data)
    except (expat.ExpatError, ET.ParseError, ValueError, LookupError) as error:
        if isinstance(error, GraphFormatError):
            raise
        raise GraphFormatError("ge_import_broken") from error


def _name(element: ET.Element) -> str:
    return element.tag.rpartition("}")[2] if isinstance(element.tag, str) else ""


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element.iter() if _name(child) == name]


def _text(element: ET.Element) -> str:
    # I look inside the element, because yEd keeps the visible text in a nested label.
    if element.text and element.text.strip():
        return element.text.strip()
    labels = [child.text.strip() for child in element.iter() if _name(child) in {"NodeLabel", "EdgeLabel"} and child.text and child.text.strip()]
    return labels[0] if labels else ""


def _graphml_rows(root: ET.Element):
    keys = {key.get("id", ""): (key.get("attr.name") or key.get("id") or "", next(
        ((child.text or "").strip() for child in key if _name(child) == "default"), "")) for key in _children(root, "key")}
    kinds = {key.get("id", ""): key.get("for", "all") for key in _children(root, "key")}
    directed = all(graph.get("edgedefault") != "undirected" for graph in _children(root, "graph"))
    for kind in ("node", "edge"):
        defaults = {name: default for id_, (name, default) in keys.items() if default and kinds[id_] in {kind, "all"}}
        for element in _children(root, kind):
            values = dict(defaults)
            for data in (child for child in element if _name(child) == "data"):
                name = keys.get(data.get("key", ""), (data.get("key", ""), ""))[0]
                nested = any(_name(child) in {"NodeLabel", "EdgeLabel"} for child in data.iter())
                if text := _text(data):
                    values["label" if nested else name] = text
            yield kind, element, values, directed and element.get("directed") != "false"


def _gexf_rows(root: ET.Element):
    titles = {}
    for holder in _children(root, "attributes"):
        for item in _children(holder, "attribute"):
            titles[holder.get("class", "node"), item.get("id", "")] = item.get("title") or item.get("id") or ""
    directed = all(graph.get("defaultedgetype", "undirected") == "directed" for graph in _children(root, "graph"))
    for kind in ("node", "edge"):
        for element in _children(root, kind):
            values = {"label": element.get("label", "")}
            for item in (child for holder in element if _name(holder) == "attvalues" for child in holder):
                key = item.get("for") or item.get("id") or ""
                values[titles.get((kind, key), key)] = item.get("value", "")
            yield kind, element, values, element.get("type") == "directed" if element.get("type") else directed


def guess_type(label: str) -> str:
    text = label.strip()
    if ident.ip_address(text):
        return "IP"
    if re.match(r"https?://", text):
        return "URL"
    if ident.email(text):
        return "Email"
    if ident.phone(text):
        return "Phone"
    if re.fullmatch(r"AS\d+", text):
        return "ASN"
    host = ident.hostname(text) if re.fullmatch(r"[^\s/@:]+\.[^\W\d_]{2,}", text) else ""
    return "Website" if host else "Custom"


def _take_metadata(values: dict[str, str], used: tuple[str, ...]) -> dict[str, str]:
    return {name.removeprefix(_META): value for name, value in values.items() if name and value and name not in used}


def _node(element: ET.Element, values: dict[str, str]) -> Node:
    folded = {name.casefold(): value for name, value in values.items()}
    label = values.get("label") or folded.get("label") or folded.get("name") or folded.get("title") or element.get("id", "")
    kind = values.get("node_type") or folded.get("type") or ""
    node = Node.from_type(label, kind if kind in NODE_TYPE_DEFAULTS else guess_type(label))
    node.description = values.get("description", "")
    node.valid_from, node.valid_to = values.get("valid_from") or None, values.get("valid_to") or None
    if values.get("mermaid_shape") in SHAPE_ID_TO_TOKENS:
        node.mermaid_shape = values["mermaid_shape"]
    if values.get("mermaid_style") and _STYLE.fullmatch(values["mermaid_style"]):
        node.mermaid_style = values["mermaid_style"]
    node.metadata = _take_metadata(values, ("label", *_NODE_FIELDS))
    if kind and kind != node.node_type:
        node.metadata.setdefault("type", kind)
    if _SAFE_ID.fullmatch(element.get("id", "")):
        node.id = element.get("id", "")
    return node


def _edge(source: str, target: str, values: dict[str, str], directed: bool) -> Edge:
    folded = {name.casefold(): value for name, value in values.items()}
    edge = Edge(source, target, label=values.get("label") or folded.get("label") or folded.get("name") or "")
    edge.edge_type = values["edge_type"] if values.get("edge_type") in EDGE_TYPES else "Connected"
    line = values.get("mermaid_line")
    edge.mermaid_line = line if line in EDGE_LINE_TYPES.values() else "-->" if directed else "---"
    if values.get("mermaid_style") and _STYLE.fullmatch(values["mermaid_style"]):
        edge.mermaid_style = values["mermaid_style"]
    edge.valid_from, edge.valid_to = values.get("valid_from") or None, values.get("valid_to") or None
    edge.metadata = _take_metadata(values, ("label", *_EDGE_FIELDS))
    return edge


def from_xml(data: bytes, name: str = "Graph") -> Graph:
    root = _parse(data)
    readers = {"graphml": _graphml_rows, "gexf": _gexf_rows}
    if _name(root) not in readers:
        raise GraphFormatError("ge_import_unknown")
    graph = Graph(name=name)
    nodes: dict[str, Node] = {}
    taken: set[str] = set()
    for kind, element, values, directed in readers[_name(root)](root):
        if kind == "node":
            if element.get("id", "") in nodes:
                continue
            node = _node(element, values)
            if node.id in taken:
                node.id = Node(label="").id
            taken.add(node.id)
            nodes[element.get("id", "")] = node
        else:
            source, target = nodes.get(element.get("source", "")), nodes.get(element.get("target", ""))
            if source and target:
                graph.edges.append(_edge(source.id, target.id, values, directed))
        if len(nodes) > MAX_NODES or len(graph.edges) > MAX_EDGES:
            raise GraphFormatError("ge_import_too_large")
    graph.nodes = list(nodes.values())
    if not graph.nodes:
        raise GraphFormatError("ge_import_empty")
    return graph


WRITERS = {".graphml": to_graphml, ".gexf": to_gexf}


def load_graph(path: str) -> Graph:
    source = Path(path)
    if source.suffix.casefold() not in WRITERS:
        return Graph.load_json(path)
    if source.stat().st_size > MAX_BYTES:
        raise GraphFormatError("ge_import_too_large")
    return from_xml(source.read_bytes(), source.stem)


def export_graph(graph: Graph, path: str) -> None:
    Path(path).write_bytes(WRITERS[Path(path).suffix.casefold()](graph))
