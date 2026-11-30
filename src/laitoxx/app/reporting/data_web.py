from __future__ import annotations

from collections import Counter

from laitoxx.shared.reports import (
    Bars,
    Bullets,
    Callout,
    Chips,
    Event,
    Finding,
    Findings,
    Metric,
    Report,
    Table,
    Timeline,
)
from laitoxx.shared.reports.data_parser import humanize, scalar

_LEVEL_TONE = {"critical": "critical", "high": "high", "medium": "medium", "low": "low", "minimal": "good", "unknown": "neutral"}


def web_crawler(data: dict) -> Report:
    summary = data.get("summary") or {}
    findings = data.get("findings") or {}
    pages = data.get("pages") or []
    report = Report("web_crawler", "Website Crawl", subject=data.get("seed_url", ""),
                    subtitle=f"{summary.get('pages', len(pages))} pages in {data.get('elapsed_seconds', 0):.0f} s")
    broken = summary.get("broken", 0)
    secrets = summary.get("secrets", 0)
    report.metrics = [Metric("Pages", summary.get("pages", len(pages)), "accent"), Metric("Broken", broken, "medium" if broken else "good"),
                      Metric("Forms", summary.get("forms", 0)), Metric("External domains", summary.get("external_domains", 0)),
                      Metric("Secrets", secrets, "critical" if secrets else "good")]
    if findings.get("secrets"):
        exposed = report.section("Exposed secrets", intro="Values that match credential or key formats. Rotate any real secret immediately.")
        exposed.add(Findings(items=[Finding("critical", f"{item.get('type', 'secret')} on {item.get('url', '')}", item.get("value", "")[:12] + "...") for item in findings["secrets"][:60]]))
    statuses = Counter(str(page.get("status") or "error")[:1] + "xx" if page.get("status") else "error" for page in pages)
    overview = report.section("Site health")
    overview.add(Bars(title="Response classes", items=[(name, count, "good" if name == "2xx" else "medium" if name in ("3xx", "4xx") else "high") for name, count in sorted(statuses.items())]))
    overview.add(Chips(title="Technologies", items=[(name, "accent") for name in findings.get("technologies", [])]))
    missing = Counter(header for page in pages for header in page.get("missing_security_headers", []))
    overview.add(Bars(title="Missing security headers (pages)", items=[(name, count, "medium") for name, count in missing.most_common(8)]))
    surface = report.section("Attack surface")
    surface.add(Bullets(title="Forms", items=findings.get("forms", [])[:80], mono=True))
    surface.add(Bullets(title="Endpoints", items=findings.get("endpoints", [])[:120], mono=True))
    surface.add(Bullets(title="External endpoints", items=findings.get("external_endpoints", [])[:80], mono=True))
    contacts = report.section("Contacts and references")
    contacts.add(Chips(title="Email addresses", items=[(value, "info") for value in findings.get("emails", [])[:80]]))
    contacts.add(Chips(title="Phone numbers", items=[(value, "info") for value in findings.get("phones", [])[:80]]))
    contacts.add(Chips(title="External domains", items=[(value, "") for value in data.get("external_domains", [])[:120]]))
    if findings.get("broken_links"):
        report.section("Broken links").add(Bullets(items=findings["broken_links"][:150], mono=True))
    report.section("Pages").add(Table(columns=["Status", "URL", "Title", "Depth", "ms"], rows=[
        [page.get("status") or "err", page.get("final_url") or page.get("url"), page.get("title", "")[:80], page.get("depth"), round(page.get("response_ms") or 0)]
        for page in pages[:400]], tones=["high" if page.get("broken") or page.get("error") else "good" for page in pages[:400]], links=(1,),
        note=f"{len(pages) - 400} more pages in the JSON export." if len(pages) > 400 else ""))
    if findings.get("comments"):
        report.section("HTML comments").add(Bullets(items=[comment[:220] for comment in findings["comments"][:60]], mono=True))
    if findings.get("robots_rules") or findings.get("sitemaps"):
        crawl = report.section("Crawl policy")
        crawl.add(Bullets(title="robots.txt rules", items=findings.get("robots_rules", [])[:80], mono=True))
        crawl.add(Bullets(title="Sitemaps", items=findings.get("sitemaps", []), mono=True))
    if data.get("issues"):
        report.section("Collection issues").add(Table(columns=list(map(humanize, data["issues"][0].keys()))[:4], rows=[[scalar(v) for v in list(issue.values())[:4]] for issue in data["issues"][:80]]))
    report.meta = [("Tool", "Web Crawler"), ("Started", str(data.get("started_at", ""))[:19]), ("Finished", str(data.get("finished_at", ""))[:19])]
    if data.get("cancelled"):
        report.notes.append("The crawl was stopped before the queue was exhausted.")
    return report


def advanced_web_scanner(data: dict) -> Report:
    target = data.get("target") or {}
    providers = data.get("providers") or []
    entities = data.get("entities") or []
    relations = data.get("relations") or []
    level = str(data.get("risk_level", "unknown")).lower()
    report = Report("advanced_web_scanner", "Attack Surface Assessment", subject=target.get("value", ""),
                    subtitle=f"{humanize(target.get('kind', ''))} target - {len(providers)} intelligence providers")
    ok = sum(1 for provider in providers if provider.get("status") == "ok")
    report.metrics = [Metric("Risk", f"{level.title()} ({data.get('risk_score', 0):.0f})", _LEVEL_TONE.get(level, "neutral")),
                      Metric("Entities", len(entities), "accent"), Metric("Relations", len(relations)),
                      Metric("Providers OK", f"{ok}/{len(providers)}", "good" if ok == len(providers) else "medium")]
    factors = data.get("risk_factors") or []
    if factors:
        risk = report.section("Risk factors", intro="Each factor adds points to the overall score; evidence explains why it applies.")
        risk.add(Bars(items=[(factor.get("label", ""), round(factor.get("points", 0), 1), "high" if factor.get("points", 0) >= 15 else "medium") for factor in factors], unit=" pts"))
        risk.add(Findings(items=[Finding("high" if factor.get("points", 0) >= 15 else "medium", factor.get("label", ""), factor.get("evidence", "")) for factor in factors]))
    kinds = Counter(entity.get("kind", "") for entity in entities)
    inventory = report.section("Entity inventory")
    inventory.add(Bars(items=[(humanize(kind), count, "accent") for kind, count in kinds.most_common(12)]))
    for kind, _count in kinds.most_common(10):
        items = [entity for entity in entities if entity.get("kind") == kind]
        inventory.add(Table(title=humanize(kind), columns=["Value", "Label", "Details"], rows=[
            [entity.get("value"), entity.get("label", ""), scalar(entity.get("metadata"), 200)] for entity in items[:150]], mono=(0,)))
    if relations:
        report.section("Relations").add(Table(columns=["Source", "Relation", "Target", "Provider", "Confidence"], rows=[
            [r.get("source"), humanize(r.get("relation", "")), r.get("target"), r.get("source_name"), r.get("confidence")] for r in relations[:400]],
            tones=[{"high": "good", "medium": "info", "low": "low"}.get(r.get("confidence"), "neutral") for r in relations[:400]], mono=(0, 2)))
    timeline = sorted(data.get("timeline") or [], key=lambda event: str(event.get("event_time", "")))
    if timeline:
        report.section("Timeline").add(Timeline(events=[Event(str(e.get("event_time", ""))[:19], f"{humanize(e.get('relation', ''))}: {e.get('subject', '')}",
                                                                f"{e.get('object', '')} ({e.get('source', '')})") for e in timeline[-120:]]))
    sources = report.section("Provider coverage")
    sources.add(Table(columns=["Provider", "Status", "Duration", "Error"], rows=[
        [p.get("name"), p.get("status"), f"{p.get('duration_ms', 0)} ms", p.get("error", "")[:160]] for p in providers],
        tones=["good" if p.get("status") == "ok" else "low" if p.get("status") in ("skipped", "quota") else "high" for p in providers]))
    failed = [p for p in providers if p.get("status") not in ("ok", "skipped")]
    if failed:
        sources.add(Callout(text=f"{len(failed)} provider(s) failed; their evidence is missing from this assessment.", tone="medium"))
    report.meta = [("Tool", "Advanced Web Scanner"), ("Started", str(data.get("started_at", ""))[:19]),
                   ("Completed", str(data.get("completed_at", ""))[:19])]
    return report
