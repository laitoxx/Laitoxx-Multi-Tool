from __future__ import annotations

import html
import math
from collections import Counter
from urllib.parse import quote

from laitoxx.shared.reports import Bars, Gallery, Image, KeyValues, Metric, Report, Table
from laitoxx.shared.reports.data_parser import blocks_for, humanize, scalar

_NODE_COLORS = {"seed": "#0098ea", "wallet": "#14b8a6", "nft": "#a855f7", "collection": "#f59e0b", "telegram": "#38bdf8",
                "username": "#22c55e", "gift": "#ec4899", "contract": "#64748b"}
_HANDLED = {"summary", "graph", "counterparties", "gift_candidates", "history", "timelines", "nft_report", "fund_flows",
            "target", "kind", "raw", "transactions"}


def _short(value: str, size: int = 10) -> str:
    value = str(value or "")
    return value if len(value) <= size * 2 + 3 else f"{value[:size]}...{value[-6:]}"


def relationship_map(graph: dict, limit: int = 40) -> str:
    nodes = sorted(graph.get("nodes") or [], key=lambda node: float(node.get("weight") or 0), reverse=True)[:limit]
    if len(nodes) < 2:
        return ""
    ids = {str(node.get("id")) for node in nodes}
    center = next((node for node in nodes if node.get("type") == "seed"), nodes[0])
    others = [node for node in nodes if node is not center]
    positions = {str(center.get("id")): (400.0, 300.0)}
    for index, node in enumerate(others):
        ring, slot = divmod(index, 16)
        count = min(16, len(others) - ring * 16)
        angle = 2 * math.pi * slot / max(count, 1) - math.pi / 2 + ring * 0.2
        radius = 150 + ring * 95
        positions[str(node.get("id"))] = (400 + radius * math.cos(angle), 300 + radius * 0.72 * math.sin(angle))
    lines = "".join(
        f'<line x1="{positions[s][0]:.0f}" y1="{positions[s][1]:.0f}" x2="{positions[t][0]:.0f}" y2="{positions[t][1]:.0f}"/>'
        for edge in graph.get("edges") or []
        if (s := str(edge.get("source"))) in ids and (t := str(edge.get("target"))) in ids and s in positions and t in positions
    )
    circles = []
    for node in nodes:
        x, y = positions[str(node.get("id"))]
        color = _NODE_COLORS.get(str(node.get("type")), "#94a3b8")
        radius = 16 if node is center else 8
        label = html.escape(_short(node.get("label") or node.get("id"), 7))
        circles.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{radius}" fill="{color}" stroke="#fff" stroke-width="2"/>'
                       f'<text x="{x:.0f}" y="{y + radius + 12:.0f}" text-anchor="middle">{label}</text>')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600"><rect width="800" height="600" fill="#04131c"/>'
           f'<g stroke="#5eead4" stroke-opacity=".35" stroke-width="1.2">{lines}</g>'
           f'<g font-family="Consolas, monospace" font-size="10" fill="#d9fbf6">{"".join(circles)}</g></svg>')
    return "data:image/svg+xml;charset=utf-8," + quote(svg, safe="")


def tongue(data: dict) -> Report:
    summary = data.get("summary") or {}
    graph = data.get("graph") or {}
    target = data.get("target") or summary.get("seed_raw") or ""
    report = Report("tongue", "TON and Telegram Investigation", subject=str(target),
                    subtitle=f"{humanize(data.get('kind', 'investigation'))} - public on-chain and Telegram evidence")
    counterparties = data.get("counterparties") or []
    gifts = data.get("gift_candidates") or []
    history = list(data.get("history") or []) + list((data.get("nft_report") or {}).get("history") or [])
    for nft, rows in (data.get("timelines") or {}).items():
        history.extend({"timeline_nft": nft, **row} for row in rows)
    report.metrics = [Metric("Graph nodes", len(graph.get("nodes") or []), "accent"), Metric("Counterparties", len(counterparties)),
                      Metric("Gift candidates", len(gifts), "accent" if gifts else "neutral"), Metric("Ownership events", len(history))]
    for key in ("balance_ton", "transactions_loaded"):
        if summary.get(key) not in (None, ""):
            report.metrics.append(Metric(humanize(key), scalar(summary[key])))
    report.section("Summary").add(KeyValues(rows=[(humanize(k), scalar(v, 200)) for k, v in summary.items() if v not in (None, "", [], {})], columns=2))
    picture = relationship_map(graph)
    if picture:
        types = Counter(str(node.get("type", "other")) for node in graph.get("nodes") or [])
        section = report.section("Relationship map", intro="The forty heaviest nodes around the seed; the JSON export contains the full graph.")
        section.add(Gallery(images=[Image(picture, "")]))
        section.add(Bars(title="Node types", items=[(humanize(kind), count, "accent") for kind, count in types.most_common(10)]))
    if counterparties:
        report.section("Counterparties").add(Table(columns=["Label", "Address", "In", "In TON", "Out", "Out TON", "Class"], rows=[
            [row.get("label", ""), _short(row.get("address")), row.get("incoming_count", 0), f"{float(row.get('incoming_ton') or 0):.6g}",
             row.get("outgoing_count", 0), f"{float(row.get('outgoing_ton') or 0):.6g}", row.get("classification", "")] for row in counterparties[:150]],
            mono=(1, 3, 5)))
    if gifts:
        report.section("Telegram collectibles").add(Table(columns=["Name", "Address", "Confidence", "Evidence"], rows=[
            [(row.get("token_info") or {}).get("name") or _short(row.get("address")), _short(row.get("address")),
             f"{float(row.get('gift_confidence') or 0):.2f}", ", ".join(map(str, row.get("gift_evidence") or []))[:160]] for row in gifts[:150]],
            tones=["good" if float(row.get("gift_confidence") or 0) >= .7 else "medium" for row in gifts[:150]], mono=(1,)))
    if history:
        history.sort(key=lambda row: str(row.get("transaction_time") or ""))
        report.section("Ownership history").add(Table(columns=["Time", "Event", "From", "To", "Confidence", "Tx"], rows=[
            [str(row.get("transaction_time") or "")[:19], row.get("event_type", ""), _short(row.get("old_owner"), 6), _short(row.get("new_owner"), 6),
             f"{float(row.get('confidence') or 0):.2f}", _short(row.get("transaction_hash"), 6)] for row in history[:400]], mono=(2, 3, 5)))
    flows = data.get("fund_flows") or {}
    if flows:
        section = report.section("Fund flows")
        for block in blocks_for(flows):
            section.add(block)
    for key, value in data.items():
        if key in _HANDLED or value in (None, "", [], {}):
            continue
        section = report.section(humanize(key))
        for block in blocks_for(value):
            section.add(block)
    report.meta = [("Tool", "TONgue"), ("Generated", str(summary.get("generated_at") or "")[:19] or "now")]
    report.notes.append("Public-only evidence. A profile association is not proof that the same person controls a wallet.")
    return report
