from __future__ import annotations

import io
import json
import os
import threading

import pytest

from laitoxx.app.commands import Command, CommandError, Parameter, commands
from laitoxx.interfaces.cli import main as cli
from laitoxx.interfaces.cli.mcp import CAPABILITIES_KEY, MODERN, VERSION_KEY, Server

META = {"_meta": {VERSION_KEY: MODERN, CAPABILITIES_KEY: {}}}


class Client:
    def __init__(self, catalog=None):
        self.requests, self.answers = os.pipe(), os.pipe()
        self.writer, self.reader = os.fdopen(self.requests[1], "wb", 0), os.fdopen(self.answers[0], "rb")
        source, target = os.fdopen(self.requests[0], "rb"), os.fdopen(self.answers[1], "wb")
        self.thread = threading.Thread(target=Server(source, target, catalog).run, daemon=True)
        self.thread.start()

    def send(self, message) -> None:
        self.writer.write((message if isinstance(message, bytes) else json.dumps({"jsonrpc": "2.0", **message}).encode()) + b"\n")

    def ask(self, method: str, params: dict | None = None, identifier=1) -> dict:
        self.send({"id": identifier, "method": method, "params": params or {}})
        return self.read()

    def read(self) -> dict:
        return json.loads(self.reader.readline())

    def close(self) -> None:
        self.writer.close()
        self.thread.join(5)
        assert not self.thread.is_alive()


def test_schemas_and_arguments():
    catalog = commands()
    for command in catalog.values():
        schema = command.schema()
        assert schema["additionalProperties"] is False and set(schema["required"]) <= set(schema["properties"])
        assert command.description and all(item["description"] for item in schema["properties"].values())
    email = catalog["email"]
    assert email.arguments({"email": "a@example.com"}) == {"email": "a@example.com", "registration": False}
    for bad in ({}, {"email": " "}, {"email": 5}, {"email": "a@b.c", "registration": "yes"}, {"email": "a@b.c", "path": "x"}):
        with pytest.raises(CommandError):
            email.arguments(bad)
    with pytest.raises(CommandError):
        catalog["username"].arguments({"username": "ann", "mode": "everything"})


def test_registration_is_off_by_default(monkeypatch):
    from laitoxx.features.osint.contact_lookup import service

    calls = []
    monkeypatch.setattr(service, "lookup_contacts", lambda value, kind, **options: calls.append(options["registration"]) or {
        "query": value, "kind": kind, "results": [
            {"source": "A", "status": "found", "final_url": "", "url": "https://a.test/", "information": [], "profiles": [], "reason": ""},
            {"source": "B", "status": "unchecked", "reason": "challenge"}]})
    command = commands()["phone"]
    report = command.run(command.arguments({"phone": "+442079460958"}), lambda: False)
    brief = command.brief(report)
    assert calls == [False] and brief["phone_profile"]["country_code"] == "GB"
    assert [item["source"] for item in brief["found"]] == ["A"] and brief["unchecked"] == {"B": "challenge"}


def run_cli(monkeypatch, *arguments: str, stdin: str = "") -> tuple[int, str]:
    output = io.StringIO()
    monkeypatch.setattr(cli.sys, "stdout", output)
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(stdin))
    return cli.main(list(arguments)), output.getvalue()


def test_options_enabled_by_default_can_be_turned_off():
    parser = cli.build_parser(commands())
    assert parser.parse_args(["telegram-connections", "@ann"]).links is True
    assert parser.parse_args(["telegram-connections", "@ann", "--no-links"]).links is False
    assert parser.parse_args(["telegram-connections", "@ann"]).transfers is False


def test_text_and_json_output(monkeypatch, tmp_path):
    code, text = run_cli(monkeypatch, "cidr", "10.0.0.0/8", "--address", "10.1.1.1")
    assert code == 0 and "contains address: yes" in text
    code, text = run_cli(monkeypatch, "extract", "-", "--json", stdin="ann@example.com")
    assert {"kind": "email", "value": "ann@example.com"} in json.loads(text)["entities"]
    (tmp_path / "log.txt").write_text("8.8.8.8", encoding="utf-8")
    code, text = run_cli(monkeypatch, "extract", f"@{tmp_path / 'log.txt'}", "--json")
    assert json.loads(text)["entities"] == [{"kind": "ip", "value": "8.8.8.8"}]


def test_errors_and_files(monkeypatch, tmp_path):
    assert run_cli(monkeypatch, "cidr", "wrong") == (1, "")
    assert run_cli(monkeypatch, "related", "IP", "1", "subdomains") == (1, "")
    first, second = str(tmp_path / "a.gexf"), str(tmp_path / "b.json")
    assert run_cli(monkeypatch, "related", "Email", "ann@example.com", "split_email", "--graph", first)[0] == 0
    assert run_cli(monkeypatch, "graph-convert", first, second)[0] == 0
    with open(second, encoding="utf-8") as saved:
        assert len(json.load(saved)["nodes"]) == 3
    assert run_cli(monkeypatch, "graph-convert", first, str(tmp_path / "c.txt"))[0] == 1
    report = tmp_path / "r.html"
    assert run_cli(monkeypatch, "email-message", "From: ann@example.com\nTo: bob@example.com\nSubject: Hi\nDate: Mon, 1 Jan 2024 10:00:00 +0000\n\nHi", "--report", str(report))[0] == 0
    assert "ann@example.com" in report.read_text(encoding="utf-8")


def test_older_clients():
    client = Client()
    assert client.ask("tools/list")["error"]["code"] == -32602
    assert client.ask("server/discover")["error"]["code"] == -32602
    answer = client.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})["result"]
    assert answer["protocolVersion"] == "2025-06-18" and "tools" in answer["capabilities"] and "resultType" not in answer
    client.send({"method": "notifications/initialized"})
    assert client.ask("ping", identifier="p") == {"jsonrpc": "2.0", "id": "p", "result": {}}
    tools = {tool["name"]: tool for tool in client.ask("tools/list")["result"]["tools"]}
    assert "email_message" in tools and tools["decode"]["annotations"]["openWorldHint"] is False
    result = client.ask("tools/call", {"name": "decode", "arguments": {"text": "0J/RgNC40LLQtdGC"}})["result"]
    assert result["isError"] is False and json.loads(result["content"][0]["text"])["results"][0]["text"] == "Привет"
    assert client.ask("initialize", {"protocolVersion": "1999-01-01"})["result"]["protocolVersion"] == "2025-11-25"
    client.close()


def test_current_clients():
    client = Client()
    found = client.ask("server/discover", META)["result"]
    assert found["supportedVersions"] == [MODERN] and found["resultType"] == "complete" and {"ttlMs", "cacheScope"} <= set(found)
    assert client.ask("tools/list", META)["result"]["resultType"] == "complete"
    result = client.ask("tools/call", {**META, "name": "cidr", "arguments": {"network": "10.0.0.0/30"}})["result"]
    assert json.loads(result["content"][0]["text"])["addresses"] == 4
    wrong = client.ask("tools/list", {"_meta": {VERSION_KEY: "2099-01-01", CAPABILITIES_KEY: {}}})["error"]
    assert wrong["code"] == -32022 and wrong["data"] == {"supported": [MODERN], "requested": "2099-01-01"}
    assert client.ask("tools/list", {"_meta": {VERSION_KEY: MODERN}})["error"]["code"] == -32602
    assert client.ask("ping", META)["error"]["code"] == -32601
    client.close()


def test_bad_messages_do_not_stop_the_server():
    client = Client()
    for message, code in ((b"{", -32700), (b"[]", -32600), (b'{"id":{},"method":"ping"}', -32600), (b'{"id":1,"method":"ping","params":[]}', -32600)):
        client.send(message)
        assert client.read()["error"]["code"] == code
    client.send(b'{"id":1,"result":{}}')
    client.send(b"")
    for params in ({"name": "none"}, {"name": ["cidr"]}, {"name": "cidr", "arguments": [1]}):
        assert client.ask("tools/call", {**META, **params})["error"]["code"] == -32602
    failed = client.ask("tools/call", {**META, "name": "cidr", "arguments": {"network": "x"}})["result"]
    assert failed["isError"] is True and "x" in failed["content"][0]["text"]
    client.close()


def test_cancelled_call_gets_no_answer():
    started, stopped = threading.Event(), threading.Event()

    def wait(_args, cancelled):
        started.set()
        while not cancelled():
            stopped.wait(0.01)
        stopped.set()
        return {}

    client = Client({"wait": Command("wait", "Wait", (Parameter("text", "Text"),), wait)})
    client.send({"id": 7, "method": "tools/call", "params": {**META, "name": "wait"}})
    assert started.wait(5)
    # I ask during the call, because a long search must not block the other requests.
    assert client.ask("tools/list", META, 8)["id"] == 8
    client.send({"method": "notifications/cancelled", "params": {"requestId": 7}})
    assert stopped.wait(5)
    assert client.ask("tools/list", META, 9)["id"] == 9
    client.close()


def test_graph_check(monkeypatch, tmp_path):
    from laitoxx.shared.graph.model import Graph, Node

    graph = Graph(name="Case")
    graph.add_node(Node.from_type("192.0.2.1:3389", "Service"))
    path = str(tmp_path / "case.json")
    graph.save_json(path)
    code, text = run_cli(monkeypatch, "graph-check", path, "--json")
    assert code == 0 and [(item["rule"], item["nodes"]) for item in json.loads(text)] == [("remote_access_port", ["192.0.2.1:3389"])]
    assert run_cli(monkeypatch, "graph-check", str(tmp_path / "none.json"))[0] == 1


def test_answers_explain_themselves():
    catalog = commands()
    message = catalog["email-message"]
    source = "From: a@example.com\nReply-To: b@other.test\nTo: c@example.com\nSubject: Hi\nDate: Mon, 1 Jan 2024 10:00:00 +0000\n\nHi"
    brief = message.brief(message.run(message.arguments({"text": source}), lambda: False))
    assert "Replies go to another domain: b@other.test" in [item["title"] for item in brief["findings"]] and "headers" not in brief
    rows = [{"site": name, "status": status, "url": "https://a.test/", "profile_url": "https://a.test/"}
            for name, status in (("A", "confirmed"), ("B", "not_found"), ("C", "rate_limited"))]
    brief = catalog["username"].brief({"username": "ann", "results": rows, "confidence_scope": "x"})
    assert brief["not_found"] == ["B"] and brief["no_answer"] == {"rate_limited": ["C"]} and "profile_url" not in brief["found"][0]
    parameters = {item.name: item for item in catalog["related"].parameters}
    assert "reverse_dns (IP)" in parameters["step"].description and "published_links" not in parameters["step"].choices
    assert "Website" in parameters["type"].choices and "Person" not in parameters["type"].choices


def test_site_command_stores_nothing(monkeypatch):
    from laitoxx.features.web_audit.site_passport import service

    given = {}
    monkeypatch.setattr(service, "collect_site_passport", lambda _url, **options: given.update(options) or {})
    command = commands()["site"]
    command.run(command.arguments({"url": "example.com"}), lambda: False)
    assert given == {"deep": False, "remember": False}
