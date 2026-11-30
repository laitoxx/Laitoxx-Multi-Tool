from __future__ import annotations

import re
from collections import Counter

from laitoxx.shared.reports import (
    Bars,
    Bullets,
    Callout,
    Chips,
    Event,
    Finding,
    Findings,
    KeyValues,
    Metric,
    Report,
    Section,
    Table,
    Timeline,
)
from laitoxx.shared.reports.data_parser import humanize, scalar
from laitoxx.shared.reports.text_parser import clean_text, parse_console

from .common import kv_lookup, severity_metrics


def _osm(lat: str, lon: str) -> str:
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=12/{lat}/{lon}"


def _trim_lists(sections: list[Section], limit: int = 60) -> None:
    for section in sections:
        for block in section.blocks:
            if isinstance(block, Bullets) and len(block.items) > limit:
                hidden = len(block.items) - limit
                block.items = [*block.items[:limit], f"... {hidden} more entries in the raw output"]


def check_ip(payload: dict) -> Report:
    text = clean_text(payload.get("output", ""))
    sections = parse_console(text, "Query")
    _trim_lists(sections)
    target = payload.get("input") or kv_lookup(sections, "ip")
    country = kv_lookup(sections, "country")
    org = kv_lookup(sections, "organization", "isp", "org/name")
    city = kv_lookup(sections, "city")
    report = Report("check_ip", "IP Address Intelligence", subject=target,
                    subtitle=" - ".join(part for part in (org, ", ".join(p for p in (city, country) if p)) if part))
    ports = kv_lookup(sections, "open ports")
    port_count = len([item for item in re.split(r"[,\s]+", ports) if item.isdigit()])
    hosted = kv_lookup(sections, "hosted domains on this ip")
    report.metrics = [Metric("Country", country.split("(")[-1].rstrip(")") if "(" in country else country or "n/a", "accent"),
                      Metric("ASN", kv_lookup(sections, "asn") or "n/a"),
                      Metric("Open ports", port_count, "medium" if port_count else "good"),
                      Metric("Hosted domains", hosted or 0)]
    report.metrics += [metric for metric in severity_metrics(sections) if metric.label == "Warnings" and metric.value]
    lat, lon = kv_lookup(sections, "latitude"), kv_lookup(sections, "longitude")
    if lat and lon and lat != "None":
        location = Section("Location", intro="Approximate location of the network block, not of a person or device.")
        location.add(KeyValues(rows=[("Coordinates", f"{lat}, {lon}"), ("Map", _osm(lat, lon)), ("City", city),
                                     ("Region", kv_lookup(sections, "region")), ("Timezone", kv_lookup(sections, "timezone"))]))
        sections.insert(0, location)
    for section in sections:
        section.title = re.sub(r"^L[\d.]+\s*\S\s*", "", section.title)
    report.meta = [("Tool", "Check IP"), ("Layers", str(len(sections)))]
    report.sections = sections
    return report


def mac_lookup(payload: dict) -> Report:
    text = clean_text(payload.get("output", ""))
    sections = parse_console(text, "Lookup")
    _trim_lists(sections)
    target = payload.get("input", "")
    nearby = [item for item in payload.get("wloc") or [] if isinstance(item, dict)]
    lat, lon = kv_lookup(sections, "latitude"), kv_lookup(sections, "longitude")
    located = bool(lat and lon and lat != "None")
    report = Report("mac_lookup", "Wireless Device Location", subject=target,
                    subtitle=kv_lookup(sections, "vendor", "manufacturer", "company") or "Access point lookup through public positioning data")
    report.metrics = [Metric("Located", "yes" if located else "no", "good" if located else "medium"),
                      Metric("Nearby access points", len(nearby), "accent"),
                      Metric("Vendor", (kv_lookup(sections, "vendor", "manufacturer", "company") or "n/a")[:20])]
    if located:
        accuracy = kv_lookup(sections, "accuracy")
        position = Section("Position", intro="Positioning databases report where an access point was observed by mobile devices.")
        position.add(KeyValues(rows=[("Coordinates", f"{lat}, {lon}"), ("Accuracy", accuracy), ("Map", _osm(lat, lon))]))
        sections.insert(0, position)
    if nearby:
        table = Table(title="Neighbouring BSSIDs", columns=["BSSID", "Latitude", "Longitude", "Accuracy"],
                      rows=[[item.get("mac", ""), item.get("lat", ""), item.get("lon", ""), item.get("accuracy", "")] for item in nearby[:300]],
                      mono=(0, 1, 2))
        sections.append(Section("Neighbourhood").add(table))
    report.meta = [("Tool", "Check MAC-address")]
    report.sections = sections
    return report


def domain_intel(data: dict) -> Report:
    domain = data.get("domain", "")
    analysis = data.get("analysis") or {}
    score = analysis.get("score")
    http = data.get("http") or {}
    tls = data.get("tls") or {}
    registration = data.get("registration") or {}
    dns = data.get("dns") or {}
    report = Report("domain_intel", "Domain Intelligence", subject=domain,
                    subtitle=http.get("title") or registration.get("registrar") or "DNS, registration, HTTP and TLS posture")
    tone = "good" if (score or 0) >= 80 else "medium" if (score or 0) >= 55 else "high"
    report.metrics = [Metric("Posture score", f"{score}/100" if score is not None else "n/a", tone),
                      Metric("Domain age", f"{registration['age_days'] // 365} y" if registration.get("age_days") else "n/a"),
                      Metric("Cert days left", tls.get("days_left", "n/a"), "medium" if (tls.get("days_left") or 99) < 21 else "neutral"),
                      Metric("Missing headers", len(http.get("missing_security_headers") or []),
                             "medium" if http.get("missing_security_headers") else "good")]
    findings = analysis.get("findings") or []
    if findings:
        report.summary = f"{domain} scores {score}/100. {len(findings)} observation(s), most severe: {findings[0].get('title', '')}."
        report.section("Assessment").add(Findings(items=[Finding(item.get("level", "info"), item.get("title", ""), item.get("detail", "")) for item in findings]))
    records = report.section("DNS records")
    records.add(Table(columns=["Type", "Value"], rows=[[kind, value] for kind, values in dns.items() for value in (values or [])], mono=(1,)))
    reg = report.section("Registration")
    reg.add(KeyValues(rows=[(humanize(key), scalar(value)) for key, value in registration.items() if key not in ("events", "entities") and value not in (None, "", [])], columns=2))
    events = registration.get("events") or {}
    if isinstance(events, dict) and events:
        ordered = sorted(events.items(), key=lambda pair: str(pair[1]))
        reg.add(Timeline(title="Lifecycle", events=[Event(str(when)[:19], humanize(name)) for name, when in ordered]))
    web = report.section("Web server")
    web.add(KeyValues(rows=[(humanize(key), scalar(value)) for key, value in http.items() if key not in ("security_headers", "missing_security_headers", "redirects") and value not in (None, "")], columns=2))
    web.add(Chips(title="Missing security headers", items=[(header, "medium") for header in http.get("missing_security_headers") or []]))
    present = http.get("security_headers") or {}
    if isinstance(present, dict):
        web.add(Table(title="Security headers", columns=["Header", "Value"], rows=[[key, value] for key, value in present.items() if value], mono=(1,)))
    if http.get("redirects"):
        web.add(Bullets(title="Redirect chain", items=[scalar(item) for item in http["redirects"]], ordered=True))
    cert = report.section("TLS certificate")
    cert.add(KeyValues(rows=[(humanize(key), scalar(value)) for key, value in tls.items() if key != "san" and value not in (None, "")], columns=2))
    cert.add(Chips(title="Subject alternative names", items=[(name, "") for name in (tls.get("san") or [])[:80]]))
    errors = data.get("errors") or {}
    if errors:
        report.section("Collection errors").add(Table(columns=["Source", "Error"], rows=[[key, value] for key, value in errors.items()]))
    subdomains = data.get("subdomains")
    if subdomains:
        _subdomains(report, subdomains)
    report.meta = [("Tool", "Domain Intelligence"), ("Collected", str(data.get("collected_at", ""))[:19])]
    return report


def _subdomains(report: Report, data: dict) -> None:
    records = data.get("records") or []
    summary = data.get("summary") or {}
    report.metrics.append(Metric("Subdomains", summary.get("discovered", len(records)), "accent"))
    section = report.section("Subdomains", intro=f"{summary.get('resolved', 0)} resolve, {summary.get('http_available', 0)} answer over HTTP.")
    sources = Counter(source for record in records for source in record.get("sources", []))
    section.add(Bars(title="Sources", items=[(name, count, "accent") for name, count in sources.most_common(8)]))
    section.add(Table(columns=["Host", "IPv4", "CNAME", "HTTP"], rows=[
        [r.get("hostname"), ", ".join(r.get("ipv4", [])[:3]), ", ".join(r.get("cname", [])[:2]), r.get("http_status") or ""] for r in records[:500]],
        tones=["good" if r.get("http_status") else "neutral" if r.get("resolves") else "low" for r in records[:500]], mono=(0, 1, 2)))


def masscan(data: dict) -> Report:
    observations = data.get("observations") or []
    options = data.get("options") or {}
    hosts = sorted({item.get("ip") for item in observations if item.get("ip")})
    report = Report("masscan", "Port Discovery", subject=data.get("target", ""),
                    subtitle=f"Resolved {data.get('resolved_target', '')} - ports {options.get('ports', '')}")
    services = Counter((item.get("fingerprint") or {}).get("service") or item.get("service") or "unknown" for item in observations)
    report.metrics = [Metric("Open ports", len(observations), "medium" if observations else "good"), Metric("Hosts", len(hosts), "accent"),
                      Metric("Services", len(services)), Metric("Duration", f"{(data.get('duration_ms') or 0) / 1000:.1f} s")]
    risky = {21: "FTP", 23: "Telnet", 445: "SMB", 3389: "RDP", 5900: "VNC", 6379: "Redis", 9200: "Elasticsearch", 27017: "MongoDB", 3306: "MySQL", 5432: "PostgreSQL"}
    exposed = [Finding("high", f"{risky[item['port']]} exposed on {item['ip']}:{item['port']}", item.get("banner", "")[:160])
               for item in observations if item.get("port") in risky]
    if exposed:
        report.section("Exposure").add(Findings(items=exposed))
    report.section("Service mix").add(Bars(items=[(name, count, "accent") for name, count in services.most_common(12)]))
    rows, tones = [], []
    for item in sorted(observations, key=lambda entry: (entry.get("ip", ""), entry.get("port", 0))):
        fp = item.get("fingerprint") or {}
        product = " ".join(part for part in (fp.get("product"), fp.get("version")) if part)
        rows.append([item.get("port"), item.get("ip"), fp.get("service") or item.get("service"), product, (item.get("banner") or "")[:140]])
        tones.append("high" if item.get("port") in risky else "info")
    report.section("Open services").add(Table(columns=["Port", "Host", "Service", "Product", "Banner"], rows=rows, tones=tones, mono=(0, 1, 4)))
    scan = report.section("Scan parameters")
    scan.add(KeyValues(rows=[(humanize(key), value) for key, value in options.items()] + [("Scanner", data.get("scanner_version", ""))], columns=2))
    if data.get("warnings"):
        scan.add(Callout(text="; ".join(data["warnings"]), tone="medium"))
    report.meta = [("Tool", "Port Scanner"), ("Rate", f"{options.get('rate', '')} pps")]
    return report
