from __future__ import annotations

import re

from laitoxx.shared.reports import Callout, Chips, Findings, KeyValues, Metric, Section
from laitoxx.shared.reports.text_parser import parse_console

from .common import ConsoleContext, kv_lookup, lift_findings, new_report, overall_tone, severity_metrics, subject_of


def _target(context: ConsoleContext) -> str:
    match = re.search(r"(?:Inspecting|Fingerprinting|Target|Auditing|Scanning)\s*:\s*(\S+)", context.text)
    return match.group(1) if match else subject_of(context.input, "url")


def http_inspector(context: ConsoleContext):
    sections = parse_console(context.text, "Request")
    target = _target(context)
    status = kv_lookup(sections, "status")
    code = int(status.split()[0]) if status[:3].isdigit() else 0
    report = new_report("http_inspector", "HTTP Inspection", context, target,
                        "Response status, redirect chain, headers, cookies and TLS certificate")
    tone = "good" if 200 <= code < 300 else "medium" if 300 <= code < 400 else "high" if code else "neutral"
    report.metrics = [Metric("Status", status or "n/a", tone), Metric("Response time", kv_lookup(sections, "response time") or "n/a", "accent")]
    cookies = next((section for section in sections if section.title.lower().startswith("cookies")), None)
    if cookies:
        count = sum(len(block.rows) for block in cookies.blocks if isinstance(block, KeyValues))
        report.metrics.append(Metric("Cookies", count))
    expiry = kv_lookup(sections, "expires", "not after", "valid until")
    if expiry:
        report.metrics.append(Metric("TLS expires", expiry[:16], "info"))
    final = kv_lookup(sections, "final url")
    if final and final.rstrip("/") != target.rstrip("/"):
        report.summary = f"The request to {target} finished at {final} with status {status}."
    elif status:
        report.summary = f"{target} answered with status {status}."
    report.sections = [section for section in [lift_findings(sections), *sections] if section]
    return report


def tech_detector(context: ConsoleContext):
    sections = parse_console(context.text, "Fingerprint")
    target = _target(context)
    report = new_report("tech_detector", "Technology Fingerprint", context, target,
                        "Server stack, frameworks, CDN and web application firewall signatures")
    detected = []
    for section in sections:
        for block in section.blocks:
            if isinstance(block, Findings):
                detected.extend((item.text, "accent") for item in block.items if item.severity == "good")
            if isinstance(block, KeyValues) and "server" in section.title.lower():
                detected.extend((f"{key}: {value}", "info") for key, value in block.rows if value)
    cdn = next((s for s in sections if s.title.upper().startswith("CDN")), None)
    waf = next((s for s in sections if s.title.upper().startswith("WAF")), None)

    def flag(section):
        if not section:
            return "n/a", "neutral"
        hits = [item.text for block in section.blocks if isinstance(block, Findings) for item in block.items if item.severity == "good"]
        return (", ".join(hits)[:24], "accent") if hits else ("none", "neutral")

    report.metrics = [Metric("Signals", len(detected), "accent"), Metric("CDN", *flag(cdn)), Metric("WAF", *flag(waf))]
    overview = Section("Detected stack", intro="Every technology signature that matched the response.")
    overview.add(Chips(items=detected))
    report.sections = [overview, *sections] if detected else sections
    return report


def cms_audit(context: ConsoleContext):
    sections = parse_console(context.text, "Audit")
    target = _target(context)
    report = new_report("cms_audit", "CMS Exposure Audit", context, target,
                        "CMS version probes, robots.txt, security.txt, sitemap and sensitive file exposure")
    exposed = re.search(r"(\d+)\s+exposed file", context.text)
    count = int(exposed.group(1)) if exposed else 0
    cms = kv_lookup(sections, "cms", "detected", "version") or ("none detected" if "No common CMS" in context.text else "n/a")
    report.metrics = [Metric("CMS", cms[:22], "accent"), Metric("Exposed files", count, "high" if count else "good"),
                      *severity_metrics(sections)[:2]]
    if count:
        report.summary = f"{count} sensitive file(s) are publicly reachable on {target}. Review and restrict them."
    report.sections = [section for section in [lift_findings(sections), *sections] if section]
    return report


def web_security(context: ConsoleContext):
    sections = parse_console(context.text, "Checks")
    target = _target(context)
    check = context.input.get("check", "all") if isinstance(context.input, dict) else "all"
    report = new_report("web_security", "Web Security Checks", context, target, f"Check set: {check}")
    grade = kv_lookup(sections, "security grade")
    report.metrics = ([Metric("Grade", grade, "good" if grade[:1] in "AB" else "medium" if grade[:1] == "C" else "high")] if grade else [])
    report.metrics += severity_metrics(sections)
    tone = overall_tone(sections)
    report.summary = {
        "critical": "Critical weaknesses were detected; address them before anything else.",
        "high": "High-severity issues were detected in the checked controls.",
        "medium": "The target passes the main checks but has hardening gaps.",
    }.get(tone, "No significant weaknesses were detected by the selected checks.")
    report.sections = [section for section in [lift_findings(sections), *sections] if section]
    return report


def database_search(context: ConsoleContext):
    sections = parse_console(context.text, "Matches", mono_text=True)
    query = subject_of(context.input)
    report = new_report("database_search", "Local Database Search", context, query, "Matches in locally stored data sets")
    sources = re.findall(
        r"(?m)^┌─\[ (.+?)(?: \((?:Parquet|MongoDB BSON)\)| -> Table: .+? \(SQLite\))? \]─", context.text
    )
    matches, files = len(sources), len(set(sources))
    report.metrics = [Metric("Matches", matches, "accent" if matches else "neutral"), Metric("Sources", files)]
    if not matches:
        sections.insert(0, Section("Result").add(Callout(text="No matches were found for this query.", tone="info")))
    report.sections = sections
    return report
