from __future__ import annotations

import json
import os
from collections import Counter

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
from laitoxx.shared.reports.data_parser import blocks_for, humanize, scalar
from laitoxx.shared.reports.text_parser import parse_console

_PRIVACY_KEYS = ("gps", "latitude", "longitude", "author", "artist", "creator", "owner", "serial", "camera", "make", "model",
                 "software", "user", "computer", "email", "company")


def _human_size(size) -> str:
    value = float(size or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return str(size)


def _analysis_sections(texts: list[str]) -> list[Section]:
    sections = []
    for index, text in enumerate(texts, 1):
        stripped = (text or "").strip()
        if not stripped:
            continue
        try:
            data = json.loads(stripped)
        except ValueError:
            data = None
        if isinstance(data, (dict, list)):
            section = Section(f"Analysis {index}")
            for block in blocks_for(data):
                section.add(block)
            sections.append(section)
        else:
            sections.extend(parse_console(stripped, f"Analysis {index}"))
    return sections


def image_search(data: dict) -> Report:
    name = os.path.basename(data.get("path", "")) or "image"
    report = Report("image_search", "Image Intelligence", subject=name, subtitle="Fingerprints, reverse search links and visual analysis")
    hashes = data.get("hashes") or {}
    urls = data.get("search_urls") or {}
    report.hero_image = data.get("thumbnail", "")
    report.metrics = [Metric("Dimensions", data.get("dimensions") or "n/a", "accent"), Metric("File size", _human_size(data.get("size"))),
                      Metric("Hashes", len(hashes)), Metric("Search engines", len(urls))]
    if report.hero_image:
        report.section("Specimen").add(Gallery(images=[Image(report.hero_image, name)]))
    identity = report.section("Fingerprints", intro="Cryptographic hashes identify the exact file; perceptual hashes survive resizing and recompression.")
    identity.add(KeyValues(rows=[(humanize(key), value) for key, value in hashes.items()], mono=True))
    if urls:
        report.section("Reverse image search").add(Table(columns=["Engine", "Search link"], rows=[[engine, url] for engine, url in urls.items()], links=(1,)))
    report.sections += _analysis_sections(data.get("analyses") or [])
    report.meta = [("Tool", "Image Search"), ("File", data.get("path", ""))]
    return report


def metadata_viewer(data: dict) -> Report:
    path = data.get("path", "")
    metadata = data.get("metadata") or {}
    privacy = data.get("privacy") or {}
    anomalies = data.get("anomalies") or []
    identity = data.get("identity") or {}
    score = privacy.get("score")
    report = Report("metadata_viewer", "File Metadata Examination", subject=os.path.basename(path) or "file",
                    subtitle=privacy.get("message", "Embedded metadata, privacy exposure and anomalies"))
    groups = Counter(str(key).split(":", 1)[0] if ":" in str(key) else "File" for key in metadata)
    leaks = privacy.get("leaks") or []
    tone = "good" if (score or 0) >= 80 else "medium" if (score or 0) >= 50 else "high"
    report.metrics = [Metric("Privacy score", f"{score}/100" if score is not None else "n/a", tone), Metric("Fields", len(metadata), "accent"),
                      Metric("Privacy leaks", len(leaks), "high" if leaks else "good"), Metric("Anomalies", len(anomalies), "medium" if anomalies else "good")]
    report.hero_image = data.get("thumbnail", "")
    findings = [Finding("high", f"{leak[0]}", str(leak[1])) for leak in leaks if isinstance(leak, (list, tuple)) and len(leak) >= 2]
    findings += [Finding("medium", str(item)) for item in anomalies]
    if findings:
        report.section("Exposure", intro="Fields that can identify a person, device or location, followed by structural anomalies.").add(Findings(items=findings))
    if report.hero_image:
        report.section("Specimen").add(Gallery(images=[Image(report.hero_image, os.path.basename(path))]))
    overview = report.section("File")
    overview.add(KeyValues(rows=[("Path", path), ("Type", os.path.splitext(path)[1].upper().lstrip(".")), ("Size", _human_size(data.get("size"))),
                                 ("SHA-256", identity.get("sha256", "")), ("Extracted with", scalar(metadata.get("ExtractedWith", "")))], mono=False))
    overview.add(Bars(title="Fields by group", items=[(group, count, "accent") for group, count in groups.most_common(10)]))
    sensitive = [(key, value) for key, value in metadata.items() if any(token in str(key).lower() for token in _PRIVACY_KEYS)]
    if sensitive:
        report.section("Sensitive fields").add(Table(columns=["Field", "Value"], rows=[[key, scalar(value, 300)] for key, value in sensitive], tones=["high"] * len(sensitive)))
    if identity.get("identity") or identity.get("entities"):
        people = report.section("Identity traces")
        people.add(KeyValues(rows=list((identity.get("identity") or {}).items())))
        people.add(Chips(title="Extracted entities", items=[(f"{item.get('kind')}: {item.get('value')}", "info") for item in identity.get("entities", [])[:80]]))
    report.section("All metadata").add(Table(columns=["Group", "Field", "Value"], rows=[
        [*(str(key).split(":", 1) if ":" in str(key) else ["File", str(key)]), scalar(value, 400)] for key, value in metadata.items() if key != "ExtractedWith"], mono=(2,)))
    report.meta = [("Tool", "Metadata Viewer")]
    return report


def steganography(data: dict) -> Report:
    mode = data.get("mode", "")
    report = Report("steganography", "Steganography Examination", subject=os.path.basename(data.get("image", "")) or "image",
                    subtitle=f"{mode} - {data.get('method', '')}")
    capacity, used = data.get("capacity") or 0, data.get("used") or 0
    report.metrics = [Metric("Operation", mode or "n/a", "accent"), Metric("Method", (data.get("method") or "n/a")[:18]),
                      Metric("Capacity", _human_size(capacity)), Metric("Encrypted", "yes" if data.get("encrypted") else "no", "good" if data.get("encrypted") else "neutral")]
    images = [Image(src, caption) for src, caption in ((data.get("cover_thumbnail"), "Cover image"), (data.get("result_thumbnail"), "Encoded result")) if src]
    if images:
        report.hero_image = images[0].src
        report.section("Images").add(Gallery(images=images))
    settings = report.section("Parameters")
    settings.add(KeyValues(rows=[("Cover image", data.get("image", "")), ("Encoded image", data.get("encoded", "")), ("Method", data.get("method", "")),
                                 ("Recommendation", data.get("recommendation", "")), ("Capacity used", f"{used} / {capacity} bytes" if capacity else "")]))
    if capacity:
        settings.add(Bars(title="Capacity usage", items=[("Payload", used, "medium" if used > capacity * .8 else "good"), ("Capacity", capacity, "accent")], unit=" B"))
    output = (data.get("output") or "").strip()
    if output:
        parsed = _analysis_sections([output])
        if parsed and mode.lower().startswith("anal"):
            report.sections += parsed
        else:
            report.section("Recovered payload").add(Text(text=output[:20000], mono=True))
    elif mode.lower().startswith("extract"):
        report.section("Result").add(Callout(text="No payload was recovered with the selected parameters.", tone="info"))
    report.meta = [("Tool", "Steganography")]
    return report


def cognipass(data: dict) -> Report:
    profile = data.get("profile") or {}
    preview = data.get("preview") or []
    report = Report("cognipass", "Targeted Password Candidates", subject=" ".join(p for p in (profile.get("first_name"), profile.get("last_name")) if p) or "profile",
                    subtitle="Dictionary derived from personal profile attributes for authorized audits")
    lengths = Counter(len(item) for item in preview)
    report.metrics = [Metric("Candidates", data.get("line_count", 0), "accent"), Metric("Dictionary size", _human_size(data.get("file_size"))),
                      Metric("Length range", f"{profile.get('minimum_length', '?')}-{profile.get('maximum_length', '?')}"), Metric("PIN mode", "yes" if profile.get("pin_only") else "no")]
    report.section("Profile inputs", intro="Attributes used to derive candidates. Protect this document like the dictionary itself.").add(
        KeyValues(rows=[(humanize(k), scalar(v)) for k, v in profile.items() if v not in (None, "", [], False) and k not in ("output_path",)], columns=2))
    if preview:
        sample = report.section("Sample candidates")
        sample.add(Bars(title="Length distribution", items=[(f"{length} chars", count, "accent") for length, count in sorted(lengths.items())]))
        sample.add(Table(columns=["#", "Candidate"], rows=[[index, value] for index, value in enumerate(preview[:200], 1)], mono=(1,)))
    report.meta = [("Tool", "CogniPass"), ("Dictionary", str(data.get("output_path", "")))]
    return report
