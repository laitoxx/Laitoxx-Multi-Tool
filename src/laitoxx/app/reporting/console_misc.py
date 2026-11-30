from __future__ import annotations

import json
import re

from laitoxx.shared.reports import Bars, Callout, Chips, KeyValues, Metric, Section, Table
from laitoxx.shared.reports.data_parser import sections_for
from laitoxx.shared.reports.text_parser import parse_console

from .common import TOOL_KINDS, ConsoleContext, new_report, severity_metrics, subject_of

_IOC_TONES = {"URL": "high", "DOMAIN": "medium", "IP": "accent", "EMAIL": "info", "PHONE": "low", "HASH": "neutral"}


def ioc_extractor(context: ConsoleContext):
    groups: dict[str, list[list[str]]] = {}
    current = "Other"
    for line in context.text.splitlines():
        header = re.match(r"^([A-Z][\w ]+?)\s*\((\d+)\):\s*$", line.strip())
        if header:
            current = header.group(1)
            continue
        item = re.match(r"^\s*\[([A-Z0-9_ ]+)\]\s+(\S+)(?:\s+\[(.+)\])?", line)
        if item and item.group(1) not in ("INFO", "WARN", "OK", "ERROR"):
            groups.setdefault(current, []).append([item.group(2), item.group(3) or "", item.group(1)])
    total = sum(len(rows) for rows in groups.values())
    report = new_report("ioc_extractor", "Indicator Extraction", context, f"{total} indicators",
                        "Network, identity and file indicators normalized from the supplied text")
    ranked = sorted(groups.items(), key=lambda pair: -len(pair[1]))
    report.metrics = [Metric("Indicators", total, "accent")] + [Metric(name, len(rows)) for name, rows in ranked[:3]]
    if "Defanged" in context.text:
        report.notes.append("Defanged indicators (hxxp, [.], [@]) were normalized before extraction.")
    overview = Section("Distribution")
    overview.add(Bars(items=[(name, len(rows), _IOC_TONES.get(rows[0][2], "accent")) for name, rows in ranked]))
    report.sections = [overview]
    for name, rows in ranked:
        section = Section(f"{name} ({len(rows)})")
        if any(row[1] for row in rows):
            section.add(Table(columns=["Value", "Classification"], rows=[row[:2] for row in rows], mono=(0,)))
        else:
            section.add(Table(columns=["#", "Value"], rows=[[index, row[0]] for index, row in enumerate(rows, 1)], mono=(1,)))
        report.sections.append(section)
    if not groups:
        report.sections = [Section("Result").add(Callout(text="No indicators were found in the supplied text.", tone="info"))]
    return report


def lua_plugin(context: ConsoleContext):
    plugin = context.plugin
    name = getattr(plugin, "name", context.tool)
    report = new_report("lua_plugin", name, context, subject_of(context.input), getattr(plugin, "description", ""))
    if plugin is not None:
        report.meta[:0] = [("Plugin", f"{plugin.name} v{plugin.version}"), ("Author", plugin.author)]
        report.metrics = [Metric("Type", plugin.plugin_type, "accent"), Metric("Version", plugin.version)]
        permissions = getattr(plugin, "permissions", None)
        if permissions is not None:
            report.metrics.append(Metric("Sandbox", "restricted" if not permissions.network or permissions.hosts else "public network", "info"))
    text = context.text
    start = min((index for index in (text.find("{"), text.find("[")) if index >= 0), default=-1)
    data = None
    if start >= 0:
        try:
            data = json.loads(text[start:])
        except ValueError:
            data = None
    log = text[:start] if data is not None else text
    sections = []
    if isinstance(data, dict):
        sections = sections_for(data)
    elif isinstance(data, list):
        sections = [Section("Result").add(Table(columns=["Value"], rows=[[json.dumps(item, ensure_ascii=False)[:300]] for item in data]))]
    log_sections = parse_console(log, "Plugin output")
    report.metrics += severity_metrics(log_sections)
    report.sections = sections + log_sections
    if plugin is not None and getattr(plugin, "permissions", None) is not None:
        report.sections.append(Section("Plugin access").add(Chips(items=[(row, "info") for row in plugin.permissions.describe()])))
    return report


def generic(context: ConsoleContext):
    kind = TOOL_KINDS.get(context.tool, "lua_plugin")
    sections = parse_console(context.text, "Results")
    report = new_report(kind, context.tool, context, subject_of(context.input))
    report.metrics = severity_metrics(sections) or [Metric("Sections", len(sections), "accent")]
    report.sections = sections or [Section("Result").add(KeyValues(rows=[("Output", "empty")]))]
    return report
