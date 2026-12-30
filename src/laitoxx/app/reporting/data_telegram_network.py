from __future__ import annotations

from laitoxx.app.telegram_network import CAUTION, english, label, names, reasons
from laitoxx.shared.reports import Bars, Callout, Gallery, Image, KeyValues, Metric, Report, Table


def network(data: dict) -> Report:
    known, gifts, coverage = names(data), data["gifts"], data["coverage"]
    report = Report("telegram", "Telegram Connections", subject=data["source"]["title"] or label(data["source"]), subtitle=label(data["source"]))
    strong = sum(item["strength"] == "strong" for item in data["people"])
    report.metrics = [Metric("ID", data["source"]["id"]), Metric("People", len(data["people"])), Metric("Strong links", strong),
                      Metric("Channels, groups, bots", len(data["places"])),
                      Metric("Visible gifts", gifts["total"]), Metric("Hidden senders", gifts["hidden"])]
    report.summary = CAUTION
    if coverage["stopped"]:
        report.section("Coverage").add(Callout(text=english(f"stopped_{coverage['stopped']}", {}), tone="warn"))
    pictures = data.get("pictures", {})
    images = [Image(f"data:image/jpeg;base64,{pictures[item['key']]}", label(item))
              for item in (data["source"], *data["people"], *data["places"]) if item["key"] in pictures][:24]
    if images:
        report.section("Profile photos").add(Gallery(images=images))
    report.section("People").add(Table(columns=["Strength", "Name", "Username", "ID", "Steps", "Reasons"], rows=[
        [english(f"strength_{item['strength']}", {}), item["title"], item["username"], item["id"], item["distance"], "; ".join(reasons(item))]
        for item in data["people"]]))
    if data["places"]:
        report.section("Channels, groups and bots").add(Table(columns=["Type", "Name", "Username", "ID", "How it is connected"], rows=[
            [english(f"kind_{item['kind']}", {}), item["title"], item["username"], item["id"] or "", "; ".join(reasons(item))]
            for item in data["places"]]))
    if data["paths"]:
        report.section("Paths to compared profiles").add(KeyValues(rows=[
            (known.get(path["to"], ""), " > ".join(known[key] for key in path["keys"]) or "No path found") for path in data["paths"]]))
    report.section("Circles").add(KeyValues(rows=[
        (f"Circle {number}", ", ".join(known[key] for key in circle)) for number, circle in enumerate(data["circles"], 1)]))
    apart = {item["key"] for item in (*data["places"], *data["others"]) if item["kind"] != "user"}
    split: tuple[list, list] = ([], [])
    for link in data["links"]:
        split[bool({link["from"], link["to"]} & apart)].append(link)
    for title, links in zip(("Links between people", "Links with channels, groups and bots"), split, strict=True):
        report.section(title).add(Table(columns=["From", "To", "Type", "Count", "First", "Last", "Messages"], rows=[
            [known[link["from"]], known[link["to"]], english(f"link_{link['kind']}", {}), link["count"], link["first"][:10], link["last"][:10],
             " | ".join(link["messages"])] for link in links]))
    report.section("Gifts by month").add(Bars(items=[(month, count, "accent") for month, count in gifts["months"].items()]))
    wallets = [(label(item), ", ".join(item["wallets"])) for item in (data["source"], *data["people"], *data["places"]) if item["wallets"]]
    report.section("TON wallets").add(KeyValues(rows=wallets, mono=True))
    report.section("Coverage").add(KeyValues(rows=[
        ("Profiles read", coverage["profiles"]), ("Closed profiles", coverage["unread"]), ("Channels read", coverage.get("channels")),
        ("Public pages read", coverage.get("pages")), ("Public pages failed", coverage.get("pages_failed")),
        ("People and channels found", coverage["found"])]))
    return report
