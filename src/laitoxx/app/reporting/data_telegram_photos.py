from __future__ import annotations

from laitoxx.features.osint.telegram.images import shrink
from laitoxx.shared.reports import Bars, Gallery, Image, KeyValues, Metric, Report, Table

_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_NOTES = {"video": "animated", "generated": "made from an emoji or a sticker", "public": "public photo", "stickers": "has stickers"}


def _time(value: str) -> str:
    return value[:19].replace("T", " ")


def photos(data: dict) -> Report:
    owner, summary, pictures = data["owner"], data["photo_summary"], data.get("pictures", {})
    report = Report("telegram", "Telegram Profile Photos", subject=owner["title"] or f"ID {owner['id']}",
                    subtitle=f"@{owner['username']}" if owner["username"] else f"ID {owner['id']}")
    report.metrics = [Metric("Photos", summary["total"]), Metric("Read", summary["read"]), Metric("Repeats", summary["repeats"]),
                      Metric("Animated", summary["videos"])]
    report.summary = "The time is the moment when the photo was added to the profile, in UTC. It is not the time when the photo was taken."
    images = [Image(f"data:image/jpeg;base64,{shrink(pictures[row['id']], 260)}", _time(row["date"]))
              for row in data["photos"] if row["id"] in pictures]
    if images:
        report.section("Gallery").add(Gallery(images=images))
    gap = summary["longest_gap"]
    report.section("Activity").add(KeyValues(rows=[
        ("First photo", _time(summary["first"])), ("Latest photo", _time(summary["last"])),
        ("Longest break", f"{gap['days']} days: {gap['from'][:10]} to {gap['to'][:10]}" if gap else ""),
        ("Added together", "; ".join(f"{_time(item['date'])}: {item['count']}" for item in summary["batches"]))]))
    for title, items in (("Years", summary["years"].items()), ("Weekdays (UTC)", zip(_DAYS, summary["weekdays"], strict=True)),
                         ("Hours (UTC)", ((f"{hour:02d}", count) for hour, count in enumerate(summary["hours_utc"])))):
        report.section(title).add(Bars(items=[(name, count, "accent") for name, count in items if count]))
    known = {row["id"]: _time(row["date"]) for row in data["photos"]}
    report.section("Photos").add(Table(columns=["Date (UTC)", "Size", "Data center", "Notes", "Similar photos", "SHA-256"], mono=(5,), rows=[
        [_time(row["date"]), f"{row['width']}x{row['height']}", row["dc"], ", ".join(text for key, text in _NOTES.items() if row[key]),
         ", ".join(known[item] for item in row["same_as"]), row["sha256"]] for row in data["photos"]]))
    return report
