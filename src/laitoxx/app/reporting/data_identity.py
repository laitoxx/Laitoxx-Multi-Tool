from __future__ import annotations

from collections import Counter
from urllib.parse import quote_plus

from laitoxx.shared.reports import (
    Bars,
    Callout,
    Chips,
    Finding,
    Findings,
    Gallery,
    Image,
    KeyValues,
    Metric,
    Report,
    Section,
    Table,
    Text,
)
from laitoxx.shared.reports.data_parser import humanize, scalar

_STATUS_TONE = {"found": "good", "confirmed": "good", "probable": "medium", "not_found": "neutral", "unchecked": "neutral",
                "error": "low", "blocked": "low", "rate_limited": "low"}
_ENGINES = {"google": "https://www.google.com/search?q={}", "bing": "https://www.bing.com/search?q={}",
            "duckduckgo": "https://duckduckgo.com/?q={}", "yandex": "https://yandex.ru/search/?text={}"}


def leak_sections(data: dict, prefix: str = "") -> list[Section]:
    databases = data.get("databases") or []
    sections = []
    summary = data.get("summary") or {}
    if summary:
        profile = Section(f"{prefix}Profile summary", intro="Distinct values merged across every database, with the number of sources.")
        for category, values in summary.items():
            profile.add(Chips(title=humanize(category), items=[(f"{value} ({count})" if count > 1 else str(value), "accent" if count > 1 else "") for value, count in values[:40]]))
        sections.append(profile)
    if data.get("addresses"):
        sections.append(Section(f"{prefix}Addresses").add(Table(columns=["Address", "Sources"], rows=[[address, count] for address, count in data["addresses"][:80]])))
    for database in databases:
        section = Section(f"{prefix}{database.get('name', 'Database')}", intro=database.get("description", "")[:600])
        records = database.get("records") or []
        for index, record in enumerate(records[:40], 1):
            rows = [(item.get("label") or humanize(item.get("key")), item.get("value")) for item in record.get("fields", [])]
            if record.get("address"):
                rows.append(("Address", record["address"]))
            title = f"Record {index}" + (" - credentials exposed" if record.get("credentials_exposed") else "")
            section.add(KeyValues(title=title, rows=rows, columns=2 if len(rows) > 6 else 1))
        if len(records) > 40:
            section.add(Callout(text=f"{len(records) - 40} more records are available in the JSON export.", tone="info"))
        sections.append(section)
    return sections


def person_search(data: dict) -> Report:
    databases = data.get("databases") or []
    exposed = sum(1 for db in databases for record in db.get("records", []) if record.get("credentials_exposed"))
    report = Report("person_search", "Person Search", subject=data.get("query", ""), subtitle="Breach database profile")
    report.metrics = [Metric("Databases", len(databases), "accent"), Metric("Records", data.get("record_count", 0)),
                      Metric("Credential exposure", exposed, "high" if exposed else "good"),
                      Metric("Masked fields", data.get("hidden_sensitive_fields", 0), "info")]
    if databases:
        report.section("Sources").add(Bars(items=[(db.get("name", ""), db.get("count") or len(db.get("records", [])), "high" if any(r.get("credentials_exposed") for r in db.get("records", [])) else "accent") for db in databases[:20]]))
    else:
        report.section("Result").add(Callout(text="No records were returned for this query.", tone="info"))
    report.sections += leak_sections(data)
    report.meta = [("Tool", "Person Search"), ("Collected", str(data.get("collected_at", ""))[:19]),
                   ("Requests left", str(data.get("requests_left", "")))]
    report.notes.append("Sensitive values remain masked exactly as shown in the application.")
    return report


def contact(data: dict, kind: str = "") -> Report:
    kind = kind or data.get("kind", "email")
    results = data.get("results") or []
    counts = Counter(result.get("status", "unchecked") for result in results)
    title = "Phone Number Dossier" if kind == "phone" else "Email Address Dossier"
    report = Report(f"{kind}_osint", title, subject=data.get("query", ""))
    report.metrics = [Metric("Sources checked", len(results), "accent"), Metric("Found", counts.get("found", 0), "good" if counts.get("found") else "neutral"),
                      Metric("Not found", counts.get("no_data", 0)), Metric("Unavailable", sum(v for k, v in counts.items() if k not in ("found", "no_data")), "low")]
    phone = data.get("phone_profile") or {}
    if phone:
        report.subtitle = " - ".join(part for part in (phone.get("international"), phone.get("country_en") or phone.get("country"), phone.get("carrier")) if part)
        numbering = report.section("Numbering plan", intro="Derived from the international numbering plan, not from the subscriber's real position.")
        numbering.add(KeyValues(rows=[(humanize(key), scalar(phone.get(key))) for key in ("international", "country_en", "area_en", "number_type", "carrier", "valid", "possible", "timezones", "calling_code") if phone.get(key) not in (None, "", [])], columns=2))
    domain = data.get("mail_domain") or {}
    if domain:
        report.section("Mail domain").add(KeyValues(rows=[(humanize(k), scalar(v)) for k, v in domain.items() if v not in (None, "", [], {})], columns=2))
    found = [r for r in results if r.get("status") == "found"]
    if found:
        hits = report.section("Matches", intro="Services that report an account or record for this identifier.")
        for result in found:
            rows = [("Source", result.get("source")), ("URL", result.get("final_url") or result.get("url"))]
            rows += [("Detail", info) for info in result.get("information", [])[:12]]
            for profile in result.get("profiles", [])[:4]:
                rows += [(humanize(k), scalar(v)) for k, v in profile.items() if v not in (None, "", [], {})][:8]
            hits.add(KeyValues(title=result.get("source", ""), rows=rows))
    checked = report.section("All sources")
    checked.add(Table(columns=["Source", "Status", "Summary"], rows=[[r.get("source"), humanize(r.get("status", "")), "; ".join(r.get("information", [])) or humanize(r.get("reason", ""))] for r in results],
                      tones=[_STATUS_TONE.get(r.get("status"), "neutral") for r in results]))
    leak = data.get("leakosint")
    if leak:
        report.metrics.append(Metric("Leak records", leak.get("record_count", 0), "high" if leak.get("record_count") else "good"))
        report.sections += leak_sections(leak, "LeakOSINT - ")
    report.meta = [("Tool", "Phone OSINT" if kind == "phone" else "Email OSINT"), ("Sources", str(data.get("source_count", len(results))))]
    if data.get("cancelled"):
        report.notes.append("The search was cancelled before every source finished.")
    return report


def username_osint(data: dict) -> Report:
    results = data.get("results") or []
    found = [r for r in results if r.get("status") in ("confirmed", "probable")]
    username = data.get("username", "")
    report = Report("username_osint", "Online Identity Dossier", subject=username,
                    subtitle=f"{len(found)} probable accounts across {len(results)} checked sites")
    confirmed = sum(1 for r in found if r.get("status") == "confirmed")
    categories = Counter(r.get("category", "other") for r in found)
    report.metrics = [Metric("Confirmed", confirmed, "good"), Metric("Probable", len(found) - confirmed, "medium"),
                      Metric("Sites checked", len(results), "accent"), Metric("Categories", len(categories))]
    avatars = data.get("avatars") or []
    if avatars:
        report.hero_image = avatars[0].get("src", "")
        report.section("Avatars", intro="Profile pictures downloaded during the search; matching images strengthen attribution.").add(
            Gallery(images=[Image(item.get("src", ""), item.get("site", "")) for item in avatars[:24]]))
    if categories:
        report.section("Footprint by category").add(Bars(items=[(humanize(name), count, "accent") for name, count in categories.most_common(12)]))
    accounts = report.section("Accounts", intro=data.get("confidence_scope", ""))
    accounts.add(Table(columns=["Site", "Profile", "Category", "Confidence", "Display name"], rows=[
        [r.get("site"), r.get("profile_url") or r.get("url"), humanize(r.get("category", "")), f"{r.get('confidence', '')}%", r.get("display_name", "")] for r in found],
        tones=[_STATUS_TONE.get(r.get("status"), "neutral") for r in found], links=(1,)))
    facts = [[r.get("site"), humanize(name), value] for r in found for name, value in (r.get("profile_facts") or {}).items()]
    if facts:
        report.section("Public profile data", intro="Values published by the account owners.").add(
            Table(columns=["Site", "Field", "Value"], rows=facts))
    links = [[r.get("site"), link] for r in found for link in r.get("profile_links") or []]
    if links:
        report.section("Linked accounts", intro="Links placed in the profiles themselves.").add(
            Table(columns=["Site", "Address"], rows=links, links=(1,)))
    evidence = [Finding("good" if r.get("status") == "confirmed" else "medium", r.get("site", ""), r.get("evidence", "")) for r in found if r.get("evidence")]
    if evidence:
        report.section("Evidence").add(Findings(items=evidence[:80]))
    correlations = data.get("account_correlations") or []
    if correlations:
        report.section("Account correlation").add(Table(columns=list(map(humanize, correlations[0].keys()))[:6],
                                                         rows=[[scalar(v, 160) for v in list(c.values())[:6]] for c in correlations[:100]]))
    report.meta = [("Tool", "Search Nick"), ("Site database", scalar(data.get("database"), 120))]
    report.notes.append("Account existence is assessed per site; identity across sites must be confirmed separately.")
    return report


def google_osint(data: dict) -> Report:
    query = data.get("query", "")
    operators = data.get("operators") or []
    engines = data.get("engines") or ["google"]
    report = Report("google_osint", "Search Query Plan", subject=query or data.get("base", ""), subtitle="Advanced operators and ready-to-run engine links")
    report.metrics = [Metric("Operators", len(operators), "accent"), Metric("Engines", len(engines)), Metric("Query length", len(query))]
    plan = report.section("Query")
    plan.add(Text(title="Final query", text=query, mono=True))
    plan.add(Table(columns=["Operator", "Value", "Rendered"], rows=[list(row) for row in operators], mono=(2,)))
    report.section("Engine links").add(Table(columns=["Engine", "URL"], rows=[[engine.title(), _ENGINES.get(engine, _ENGINES["google"]).format(quote_plus(query))] for engine in engines], links=(1,)))
    report.meta = [("Tool", "Google Osint"), ("Base query", data.get("base", ""))]
    return report
