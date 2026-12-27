from __future__ import annotations

from laitoxx.features.osint.email_message.findings import describe
from laitoxx.shared.reports import Finding, Findings, KeyValues, Metric, Report, Table

_RISKS = {"high": "high", "medium": "medium", "low": "low", "none": "good"}
_STATES = {"confirmed": "good", "claimed": "medium", "failed": "high", "unknown": "neutral"}


def _people(items: list[dict]) -> str:
    return ", ".join(f"{item['name']} <{item['address']}>" if item["name"] else item["address"] for item in items)


def _time(value: str) -> str:
    return value[:19].replace("T", " ")


def email_message(data: dict) -> Report:
    report = Report("email_message", "Email Message Analysis", subject=data["subject"] or "No subject",
                    subtitle=_people([data["sender"]]))
    problems = sum(item["severity"] != "info" for item in data["findings"])
    report.metrics = [
        Metric("Risk", data["risk"] if data["risk"] != "none" else "no signs", _RISKS[data["risk"]]),
        Metric("Sender", data["sender_state"], _STATES[data["sender_state"]]),
        Metric("Servers", len(data["route"])),
        Metric("Links", len(data["links"])),
        Metric("Attachments", len(data["attachments"])),
    ]
    report.summary = f"{problems} warning sign(s) found. The absence of signs does not prove that a letter is safe."
    report.section("Findings").add(Findings(items=[Finding(item["severity"], *describe(item)) for item in data["findings"]]))
    rows = [
        ("From", _people([data["sender"]])), ("To", _people(data["to"])), ("Copy", _people(data["copy"])),
        ("Reply to", _people(data["reply_to"])), ("Return path", data["return_path"]), ("Date (UTC)", _time(data["date"])),
        ("Message-ID", data["message_id"]), ("Mail program", data["mailer"]), ("SHA-256", data["sha256"]),
    ]
    report.section("Letter").add(KeyValues(rows=[row for row in rows if row[1]]))
    checks = report.section("Sender checks")
    checks.add(Table(title="Results written by the receiving server", columns=["Check", "Result", "Domain", "Details"], rows=[
        [item["method"].upper(), item["result"], item["domain"], item["detail"]] for item in data["authentication"]["results"]
    ]))
    checks.add(Table(title="DKIM signatures", columns=["Domain", "Selector", "Text", "Signature"], rows=[
        [item["domain"], item["selector"], item["body"].replace("_", " "), item["signature"].replace("_", " ")]
        for item in data["signatures"]
    ]))
    if data["dmarc_policy"]:
        checks.add(KeyValues(rows=[("DMARC policy", data["dmarc_policy"])]))
    report.section("Path of the letter", intro="The first servers may have been described by the sender.").add(Table(
        columns=["From", "IP", "Received by", "Protocol", "Encrypted", "Time (UTC)", "Delay, s"],
        rows=[[hop["from"], hop["ip"], hop["by"], hop["protocol"], "yes" if hop["encrypted"] else "no", _time(hop["time"]),
               "" if hop["delay"] is None else hop["delay"]] for hop in data["route"]],
    ))
    # I leave links as plain text, so a reader of the report cannot open a dangerous one by accident.
    report.section("Links").add(Table(columns=["Address", "Shown text", "Signs"], mono=(0,), rows=[
        [link["url"], link["text"], ", ".join(link["flags"]).replace("_", " ")] for link in data["links"]
    ]))
    report.section("Attachments").add(Table(columns=["Name", "Type", "Bytes", "SHA-256", "Signs"], mono=(3,), rows=[
        [entry["name"], entry["type"], entry["size"], entry["sha256"], ", ".join(entry["flags"]).replace("_", " ")]
        for entry in data["attachments"]
    ]))
    report.section("Headers").add(Table(columns=["Header", "Value"], rows=data["headers"], mono=(1,)))
    report.meta = [("Tool", "Email Analyzer"), ("Collected", data["collected_at"][:19])]
    if data["file"]:
        report.meta.append(("File", data["file"]))
    return report
