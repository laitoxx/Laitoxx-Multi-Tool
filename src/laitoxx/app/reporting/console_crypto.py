from __future__ import annotations

import math
import re

from laitoxx.shared.reports import (
    Bars,
    Bullets,
    Callout,
    Chips,
    Finding,
    Findings,
    KeyValues,
    Metric,
    Section,
    Table,
    Text,
)
from laitoxx.shared.reports.text_parser import parse_console

from .common import ConsoleContext, kv_lookup, new_report, subject_of, table_rows


def text_hasher(context: ConsoleContext):
    sections = parse_console(context.text, "Digest")
    fallback = str(context.input.get("algorithm", "")) if isinstance(context.input, dict) else ""
    algorithm = kv_lookup(sections, "algorithm") or fallback
    digest = kv_lookup(sections, "hashed text", "hash", "digest")
    source = kv_lookup(sections, "original text")
    report = new_report("text_hasher", "Digest Computation", context, algorithm.upper(), "One-way digest of the supplied text")
    report.metrics = [Metric("Algorithm", algorithm.upper() or "n/a", "accent"), Metric("Digest bits", len(digest) * 4 if digest else 0),
                      Metric("Input chars", len(source))]
    result = Section("Digest")
    result.add(Text(title="Hex digest", text=digest, mono=True))
    result.add(KeyValues(rows=[("Input", source), ("Algorithm", algorithm), ("Hex length", len(digest))]))
    report.sections = [result]
    return report


def hash_identifier(context: ConsoleContext):
    target = subject_of(context.input, "hash")
    candidates = [line.strip()[2:] for line in context.text.splitlines() if line.strip().startswith("- ")]
    report = new_report("hash_identifier", "Hash Type Identification", context, target, "Candidate algorithms ranked by likelihood")
    charset = "hex" if re.fullmatch(r"[0-9a-fA-F]+", target or "") else "base64/other"
    report.metrics = [Metric("Candidates", len(candidates), "accent"), Metric("Length", len(target)), Metric("Charset", charset)]
    top = Section("Most likely", intro="The first matches are the most common algorithms for this length and alphabet.")
    top.add(Chips(items=[(name, "accent" if index < 3 else "") for index, name in enumerate(candidates[:12])]))
    full = Section("All candidates")
    full.add(Bullets(items=candidates, ordered=True))
    report.sections = [top, full] if candidates else parse_console(context.text)
    return report


def rainbow_table(context: ConsoleContext):
    sections = parse_console(context.text, "Generation")
    data = context.input if isinstance(context.input, dict) else {}
    report = new_report("rainbow_table", "Rainbow Table Generation", context, str(data.get("algorithm", "")).upper(),
                        "Precomputed hash chains for authorized password audits")
    report.metrics = [Metric(label, data.get(key), "accent" if index == 0 else "neutral") for index, (label, key) in
                      enumerate((("Chains", "chains"), ("Chain length", "chain_length"), ("Max length", "length"))) if data.get(key)]
    report.sections = sections
    return report


def jwt_analyzer(context: ConsoleContext):
    sections = parse_console(context.text, "Token")
    algorithm = kv_lookup(sections, "alg") or "n/a"
    expired = "EXPIRED" in context.text.upper()
    report = new_report("jwt_analyzer", "JSON Web Token Analysis", context, subject_of(context.input, "token")[:48] + "...",
                        "Decoded header and claims with lifetime and signature observations")
    claims = next((s for s in sections if s.title.lower() == "payload"), None)
    count = sum(len(b.rows) for b in claims.blocks if isinstance(b, KeyValues)) if claims else 0
    report.metrics = [Metric("Algorithm", algorithm, "high" if algorithm.lower() == "none" else "accent"),
                      Metric("Lifetime", "expired" if expired else "valid", "high" if expired else "good"), Metric("Claims", count)]
    notes = []
    if algorithm.lower() == "none":
        notes.append(Finding("critical", "Unsigned token (alg=none)", "Servers must reject tokens without a signature."))
    if algorithm.upper().startswith("HS"):
        notes.append(Finding("low", "Shared-secret signature", "HMAC tokens are only as strong as the secret; test it against weak wordlists."))
    if expired:
        notes.append(Finding("medium", "The exp claim is in the past", "An accepting server would indicate missing expiry validation."))
    cracked = re.search(r"(?i)secret (?:found|cracked)[: ]+(.+)", context.text)
    if cracked:
        notes.append(Finding("critical", "Signing secret recovered from wordlist", cracked.group(1).strip()))
    observations = Section("Observations").add(Findings(items=notes))
    report.sections = [observations, *sections]
    return report


def text_cipher(context: ConsoleContext):
    data = context.input if isinstance(context.input, dict) else {}
    match = re.search(r"Result\s*\S\s*(\S+)\s*\S\s*(\S+)\n(.*)", context.text, re.S)
    mode, action, result = (match.group(1), match.group(2), match.group(3).strip()) if match else (data.get("mode", ""), data.get("action", ""), context.text.strip())
    source = str(data.get("text", ""))
    report = new_report("text_cipher", "Text Transformation", context, f"{mode} / {action}", "Input and transformed output")
    report.metrics = [Metric("Mode", mode or "n/a", "accent"), Metric("Action", action or "n/a"),
                      Metric("Input chars", len(source)), Metric("Output chars", len(result))]
    body = Section("Transformation")
    body.add(Text(title="Input", text=source, mono=True))
    body.add(Text(title="Output", text=result, mono=True))
    options = {key: value for key, value in data.items() if key not in ("text", "mode", "action") and value not in ("", None, {})}
    body.add(KeyValues(title="Options", rows=list(options.items())))
    report.sections = [body]
    return report


def _entropy(password: str) -> float:
    pools = [(r"[a-z]", 26), (r"[A-Z]", 26), (r"[0-9]", 10), (r"[^A-Za-z0-9]", 33)]
    size = sum(count for pattern, count in pools if re.search(pattern, password))
    return len(password) * math.log2(size) if size else 0.0


def password_generator(context: ConsoleContext):
    lines = [line.strip() for line in context.text.splitlines()]
    passwords = [line for line in lines if line and not re.match(r"^(Pool size|\[|[─-╿])", line) and " " not in line]
    pool = re.search(r"Pool size:\s*(\d+)", context.text)
    data = context.input if isinstance(context.input, dict) else {}
    report = new_report("password_generator", "Password Generation", context, f"{len(passwords)} x {data.get('length', '?')} characters",
                        "Cryptographically random passwords with estimated strength")
    pool_size = int(pool.group(1)) if pool else 0
    bits = math.log2(pool_size) * int(data.get("length") or 0) if pool_size else (_entropy(passwords[0]) if passwords else 0)
    tone = "good" if bits >= 80 else "medium" if bits >= 60 else "high"
    report.metrics = [Metric("Passwords", len(passwords), "accent"), Metric("Entropy", f"{bits:.0f} bits", tone), Metric("Pool", pool_size)]
    table = Table(columns=["#", "Password", "Estimated bits"], rows=[[i, p, f"{_entropy(p):.0f}"] for i, p in enumerate(passwords, 1)], mono=(1,))
    strength = Bars(title="Strength", items=[(f"#{i}", round(_entropy(p)), "good" if _entropy(p) >= 80 else "medium") for i, p in enumerate(passwords[:20], 1)], unit=" bits")
    rules = [(key.replace("use_", "").title(), "yes" if value else "no") for key, value in data.items() if key.startswith("use_")]
    section = Section("Generated passwords", intro="Store these in a password manager and destroy this document after use.")
    section.add(table).add(strength).add(KeyValues(title="Character rules", rows=rules, columns=2))
    report.sections = [section]
    return report


def regex_tester(context: ConsoleContext):
    data = context.input if isinstance(context.input, dict) else {}
    pattern = str(data.get("pattern", ""))
    blocks = re.split(r"\n\s*\[(\d+)\]\s+", "\n" + context.text)
    matches = []
    for index in range(1, len(blocks) - 1, 2):
        body = blocks[index + 1]
        position = body.splitlines()[0].strip()
        match = re.search(r"match\s*:\s*'(.*)'", body)
        groups = "; ".join(f"{g}={v}" for g, v in re.findall(r"group (\S+):\s*'(.*)'", body))
        matches.append([blocks[index], match.group(1) if match else "", position, groups])
    report = new_report("regex_tester", "Regular Expression Test", context, pattern, f"Flags: {', '.join(data.get('flags') or []) or 'none'}")
    report.metrics = [Metric("Matches", len(matches), "accent" if matches else "medium"),
                      Metric("Groups", len(re.findall(r"\((?!\?)", pattern))), Metric("Subject chars", len(str(data.get("text", ""))))]
    section = Section("Matches")
    section.add(Text(title="Pattern", text=pattern, mono=True))
    section.add(Table(columns=["#", "Match", "Position", "Groups"], rows=matches, mono=(1, 3)))
    if not matches:
        section.add(Callout(text="The pattern did not match the subject text.", tone="medium"))
    section.add(Text(title="Subject", text=str(data.get("text", ""))[:6000], mono=True))
    report.sections = [section]
    return report


def cidr(context: ConsoleContext):
    sections = parse_console(context.text, "Network", mono_text=True)
    network = kv_lookup(sections, "cidr") or subject_of(context.input, "cidr")
    report = new_report("cidr", "Subnet Plan", context, network, "Addressing, host range and subnet split")
    report.metrics = [Metric("Usable hosts", kv_lookup(sections, "usable hosts") or "n/a", "accent"),
                      Metric("Mask", kv_lookup(sections, "subnet mask") or kv_lookup(sections, "prefix length") or "n/a"),
                      Metric("Broadcast", kv_lookup(sections, "broadcast") or "n/a")]
    subnets = table_rows(sections, "subnets")
    for section in sections:
        if section.title.lower().startswith("subnets") and subnets:
            parsed = [re.match(r"(\S+)\s+hosts:\s*(\S+)\s*-\s*(\S+)", str(row[1])) for row in subnets]
            section.blocks = [block for block in section.blocks if not isinstance(block, Table)]
            section.add(Table(columns=["#", "Subnet", "First host", "Last host"],
                              rows=[[row[0], *(m.groups() if m else (row[1], "", ""))] for row, m in zip(subnets, parsed, strict=False)], mono=(1, 2, 3)))
    report.sections = sections
    return report
