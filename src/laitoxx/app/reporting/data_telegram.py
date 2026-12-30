from __future__ import annotations

from laitoxx.shared.reports import Bars, KeyValues, Metric, Report, Table
from laitoxx.shared.reports.data_parser import humanize

from .data_telegram_calls import calls
from .data_telegram_network import network
from .data_telegram_photos import photos


def _time(value: str) -> str:
    return value[:19].replace("T", " ")


def telegram(data: dict) -> Report:
    kinds = (("messages", _messages), ("people", network), ("photo_summary", photos), ("calls", calls))
    build = next((item for key, item in kinds if key in data), _profile)
    report = build(data)
    report.meta = [("Tool", "Telegram Worker"), ("Collected", _time(data["collected_at"]))]
    return report


def _profile(data: dict) -> Report:
    report = Report("telegram", "Telegram Profile", subject=data["title"] or "No name", subtitle=data["link"])
    report.metrics = [Metric("ID", data["id"] or "unknown"), Metric("Type", data["kind"]), Metric("Data center", data["dc"] or "unknown"),
                      Metric("Usernames", len(data["usernames"]))]
    report.summary = "The data center stores the visible profile photo. It is usually the home data center of the account."
    report.section("Profile").add(KeyValues(rows=[
        ("Usernames", ", ".join(f"@{name}" for name in data["usernames"])), ("Description", data["about"]),
        ("Marks", ", ".join(humanize(flag) for flag in data["flags"]))]))
    rows = [(humanize(key), "; ".join(value) if isinstance(value, list) else value) for key, value in data["details"].items()
            if value not in (None, "", [])]
    report.section("Details").add(KeyValues(rows=rows))
    report.section("Profile photos").add(Table(columns=["Date (UTC)", "Data center", "Video"], rows=[
        [_time(item["date"]), item["dc"], "yes" if item["video"] else "no"] for item in data["photos"]]))
    report.section("Linked profiles").add(Table(columns=["Type", "ID", "Name", "Username"], rows=[
        [item["kind"], item["id"], item["title"], item["username"]] for item in data["linked"]]))
    return report


def _messages(data: dict) -> Report:
    report = Report("telegram", "Telegram Messages", subject=data["chat"]["title"], subtitle=f"@{data['chat']['username']}")
    report.metrics = [Metric("Messages", len(data["messages"])), Metric("Authors", len(data["authors"]))]
    if data["query"]:
        report.summary = f"Search: {data['query']}"
    report.section("Authors").add(Table(columns=["ID", "Name", "Username", "Messages"], rows=[
        [item["id"], item["title"], item["username"], item["messages"]] for item in data["authors"]]))
    report.section("Hours (UTC)").add(Bars(items=[
        (f"{hour:02d}", count, "accent") for hour, count in enumerate(data["hours_utc"]) if count]))
    report.section("Messages").add(Table(columns=["Date (UTC)", "Author", "Text", "Attachment", "Forwarded from", "Link"], links=(5,), rows=[
        [_time(item["date"]), item["sender"]["title"] if item["sender"] else "", item["text"], item["media"], item["forwarded_from"],
         item["link"]] for item in data["messages"]]))
    return report
