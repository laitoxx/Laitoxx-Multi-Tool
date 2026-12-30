from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path

from laitoxx.app.commands import Command, commands

MAX_INPUT = 25_000_000


def _utf8() -> None:
    # I set the encoding, because a redirected stream on Windows uses the regional code page.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def build_parser(catalog: dict[str, Command]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cli.py", description="Laitoxx without a window. Results go to the standard output.")
    groups = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for command in catalog.values():
        entry = groups.add_parser(command.name, help=command.description, description=command.description)
        for item in command.parameters:
            flag = "--" + item.name
            if item.kind == "boolean":
                action = argparse.BooleanOptionalAction if item.default else "store_true"
                entry.add_argument(flag, action=action, default=bool(item.default), help=item.description)
            elif item.required:
                note = " (- reads the standard input, @name reads a file)" if item.name == "text" else ""
                entry.add_argument(item.name, help=item.description + note, choices=item.choices or None, metavar=item.name.upper())
            else:
                kind = int if item.kind == "integer" else str
                entry.add_argument(flag, type=kind, default=item.default, choices=item.choices or None, help=item.description)
        entry.add_argument("--json", action="store_true", help="print the complete result as JSON")
        if command.report_kind:
            entry.add_argument("--report", metavar="FILE.html", help="also save an HTML report")
        if command.name == "related":
            entry.add_argument("--graph", metavar="FILE", help="also save a graph: .json, .graphml or .gexf")
    convert = groups.add_parser("graph-convert", help="Convert a graph between JSON, GraphML and GEXF")
    convert.add_argument("source")
    convert.add_argument("target")
    check = groups.add_parser("graph-check", help="Draw conclusions from a saved graph with the built-in rules and your own ones")
    check.add_argument("source")
    check.add_argument("--json", action="store_true", help="print the complete result as JSON")
    groups.add_parser("mcp", help="Run a server for AI assistants on the standard input and output (Model Context Protocol)")
    return parser


def read_text(value: str) -> str:
    if value == "-":
        return sys.stdin.read(MAX_INPUT)
    if value.startswith("@") and len(value) > 1:
        with open(value[1:], encoding="utf-8", errors="replace", newline="") as source:
            return source.read(MAX_INPUT)
    return value


def format_text(value, indent: int = 0) -> str:
    space = "  " * indent
    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            if item in ("", None, [], {}):
                continue
            name = str(key).replace("_", " ")
            if isinstance(item, (dict, list)):
                lines += [f"{space}{name}:", format_text(item, indent + 1)]
            else:
                lines.append(f"{space}{name}: {format_text(item)}")
        return "\n".join(lines)
    if isinstance(value, list):
        blocks = []
        for item in value:
            block = format_text(item, indent + 1)
            blocks.append(f"{space}- {block.lstrip()}" if block.strip() else "")
        return "\n".join(block for block in blocks if block)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def save_graph(data, target: str) -> None:
    from laitoxx.shared.graph.exchange import WRITERS, export_graph

    suffix = Path(target).suffix.casefold()
    if suffix in WRITERS:
        export_graph(data, target)
    elif suffix == ".json":
        data.save_json(target)
    else:
        raise ValueError("The graph file must end with .json, .graphml or .gexf")


def _convert(source: str, target: str) -> None:
    from laitoxx.shared.graph.exchange import load_graph

    save_graph(load_graph(source), target)


def _check(source: str, as_json: bool) -> None:
    from laitoxx.core.localization.i18n import TRANSLATIONS
    from laitoxx.core.settings.paths import BUNDLED_GRAPH_RULES_FILE, GRAPH_RULES_DIR
    from laitoxx.shared.graph.exchange import load_graph
    from laitoxx.shared.graph.rules import check_graph, load_rules

    rules, problems = load_rules(BUNDLED_GRAPH_RULES_FILE, GRAPH_RULES_DIR)
    for problem in problems:
        print(f"Skipped: {problem}", file=sys.stderr)
    texts = TRANSLATIONS["en"]
    found = [{
        "severity": item.rule.severity, "rule": item.rule.identifier,
        "title": texts[f"gr_title_{item.rule.identifier}"] if item.rule.builtin else item.rule.title,
        "advice": texts[f"gr_advice_{item.rule.identifier}"] if item.rule.builtin else item.rule.advice,
        "value": item.value, "nodes": list(item.labels),
    } for item in check_graph(load_graph(source), rules)]
    print(json.dumps(found, ensure_ascii=False, indent=2) if as_json else format_text(found) or "Nothing was found")


def _run(command: Command, options: dict) -> None:
    given = {item.name: options[item.name] for item in command.parameters}
    if "text" in given:
        given["text"] = read_text(given["text"])
    # I send the messages of the features to the error stream, so the output stays suitable for other programs.
    with contextlib.redirect_stdout(sys.stderr):
        result = command.run(command.arguments(given), lambda: False)
        if options.get("report"):
            from laitoxx.app.reporting import data_report
            from laitoxx.shared.reports import render_html

            Path(options["report"]).write_text(render_html(data_report(command.report_kind, result)), encoding="utf-8")
        if options.get("graph"):
            from laitoxx.shared.graph.model import Graph

            save_graph(Graph.from_dict(result["graph"]), options["graph"])
    if options["json"]:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        print(format_text(command.brief(result) if command.brief else result) or "Nothing was found")


def _prepare(server: bool) -> None:
    from laitoxx.app.telegram_access import set_password_source
    from laitoxx.core.settings.network_manager import NetworkManager

    from .password import ask_in_terminal, ask_in_window

    # I apply the saved proxy rules here, because without a window nothing else loads them.
    NetworkManager.apply()
    set_password_source(ask_in_window if server else ask_in_terminal)


def main(arguments: list[str] | None = None) -> int:
    _utf8()
    catalog = commands()
    options = vars(build_parser(catalog).parse_args(arguments))
    try:
        _prepare(options["command"] == "mcp")
        if options["command"] == "mcp":
            from .mcp import serve

            serve()
        elif options["command"] == "graph-convert":
            _convert(options["source"], options["target"])
        elif options["command"] == "graph-check":
            _check(options["source"], options["json"])
        else:
            _run(catalog[options["command"]], options)
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        print(f"Error: {error or type(error).__name__}", file=sys.stderr)
        return 1
    return 0
