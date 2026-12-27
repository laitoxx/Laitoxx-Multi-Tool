from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from laitoxx.features.utilities.ioc_extractor import Entity, extract_entities

from .attachments import describe_attachments
from .authentication import collect_results, sender_state
from .dkim import check_signatures, dmarc_policy
from .findings import evaluate, risk_of
from .links import extract_links
from .parser import MAX_BYTES, MessageError, addresses, decode_text, domain_of, organization, parse_message
from .route import build_route, origin_ip, parse_date


def analyze_file(path: str | Path, *, check_dns: bool = False) -> dict:
    source = Path(path)
    if source.stat().st_size > MAX_BYTES:
        raise MessageError("too_large")
    report = analyze_message(source.read_bytes(), check_dns=check_dns)
    report["file"] = source.name
    return report


def analyze_message(source: bytes | str, *, check_dns: bool = False) -> dict:
    parsed = parse_message(source)
    senders = addresses(parsed.values("From"))
    sender = senders[0] if senders else {"name": "", "address": ""}
    domain = domain_of(sender["address"])
    route = build_route(parsed.values("Received"))
    auth = collect_results(parsed, route)
    signatures = check_signatures(parsed.raw, exact=isinstance(source, bytes), check_dns=check_dns)
    links = extract_links(parsed.text, parsed.html)
    date = parse_date(parsed.first("Date"))
    report = {
        "file": "",
        "collected_at": datetime.now(UTC).isoformat(),
        "size": len(parsed.raw),
        "sha256": hashlib.sha256(source if isinstance(source, bytes) else parsed.raw).hexdigest(),
        "subject": decode_text(parsed.first("Subject")),
        "sender": {**sender, "domain": domain},
        "sender_lines": max(len(parsed.values("From")), len(senders)),
        "to": addresses(parsed.values("To")),
        "copy": addresses(parsed.values("Cc")),
        "reply_to": addresses(parsed.values("Reply-To")),
        "return_path": parsed.first("Return-Path").strip(" <>\r\n"),
        "date": date.isoformat() if date else "",
        "message_id": parsed.first("Message-ID").strip(),
        "mailer": decode_text(parsed.first("X-Mailer") or parsed.first("User-Agent")),
        "route": route,
        "origin_ip": origin_ip(route, parsed.first("X-Originating-IP")),
        "authentication": auth,
        "signatures": signatures,
        "sender_state": sender_state(auth, signatures, domain),
        "dns_checked": check_dns,
        "dmarc_policy": dmarc_policy(domain, organization(domain)) if check_dns and domain else "",
        "links": links["items"],
        "image_hosts": links["image_hosts"],
        "tracking": links["tracking"],
        "forms": links["forms"],
        "attachments": describe_attachments(parsed.parts),
        "headers": [[name, decode_text(value)] for name, value in parsed.headers],
        "text": parsed.text[:20_000],
    }
    report["findings"] = evaluate(report)
    report["risk"] = risk_of(report["findings"])
    return report


def clues(report: dict) -> list[Entity]:
    # I pass on only the traces of the sender, so the recipient does not end up in the graph.
    lines = [report["sender"]["address"], report["return_path"], *(item["address"] for item in report["reply_to"])]
    lines += [hop["ip"] for hop in report["route"] if hop["public"]] + [report["origin_ip"]]
    lines += [link["url"] for link in report["links"]] + report["forms"]
    lines += [entry["sha256"] for entry in report["attachments"] if not entry["inline"]]
    return extract_entities("\n".join(filter(None, lines)))
