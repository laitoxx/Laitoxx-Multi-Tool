from __future__ import annotations

from laitoxx.shared.reports import KeyValues, Metric, Report

_NAMES = {"android": "Telegram for Android", "ios": "Telegram for iOS", "desktop": "Telegram Desktop", "telegram_x": "Telegram X",
          "web": "Telegram Web"}
_MATCH = {"exact": "versions and their order match", "set": "only the set of versions matches, the order differs",
          "unknown": "this list is not in the table"}


def _client(item: dict) -> str:
    versions = f"{item['first']} to {item['last']}" if item["last"] else f"{item['first']} or newer"
    return f"{_NAMES[item['client']]} {versions}" if item["first"] else _NAMES[item["client"]]


def calls(data: dict) -> Report:
    report = Report("telegram", "Telegram Incoming Calls", subject=f"{len(data['calls'])} calls", subtitle="Clients of the callers")
    report.metrics = [Metric("Calls", len(data["calls"])), Metric("Recognized", sum(1 for item in data["calls"] if item["clients"]))]
    report.summary = ("The client is found by the list of call library versions, so only a range of app versions is known. "
                      "Unofficial clients can look like official ones.")
    for call in data["calls"]:
        caller = call["caller"]
        report.section(f"Call at {call['date'][:19].replace('T', ' ')} UTC").add(KeyValues(rows=[
            ("Caller", caller["title"]), ("Username", f"@{caller['username']}" if caller["username"] else ""), ("ID", caller["id"]),
            ("Probable client", "; ".join(_client(item) for item in call["clients"]) or "Unknown"), ("Match", _MATCH[call["match"]]),
            ("Video", "yes" if call["video"] else "no"), ("Library versions", ", ".join(call["versions"]))]))
    return report
