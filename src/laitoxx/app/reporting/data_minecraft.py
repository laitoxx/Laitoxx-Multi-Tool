from __future__ import annotations

from collections import Counter

from laitoxx.shared.reports import (
    Bars,
    Callout,
    Chips,
    Event,
    Finding,
    Findings,
    Gallery,
    Image,
    KeyValues,
    Metric,
    Report,
    Table,
    Timeline,
)

_STATE_TONE = {"ok": "good", "found": "good", "not_found": "neutral", "skipped": "neutral", "blocked": "low", "rate_limited": "low"}
_CONFIDENCE = {"confirmed": "critical", "high": "high", "medium": "medium", "low": "low"}


def minecraft(data: dict) -> Report:
    identity = data.get("identity") or {}
    servers = data.get("servers") or []
    profiles = data.get("profiles") or []
    sanctions = data.get("sanctions") or []
    renders = data.get("renders") or {}
    capes = [cape for cape in data.get("capes") or [] if cape.get("active")]
    username = identity.get("username") or data.get("query", "")
    report = Report("minecraft", "Minecraft Player Dossier", subject=username,
                    subtitle=("Premium Java Edition account" if identity.get("premium") else "No premium account - offline-mode name only")
                    + (f" - {len(identity.get('aliases') or [])} known names" if identity.get("aliases") else ""))
    report.hero_image = renders.get("body") or renders.get("head", "")
    hours = sum(float(record.get("hours_played") or 0) for record in servers)
    report.metrics = [Metric("Servers", len(servers), "accent"), Metric("Hours tracked", f"{hours:,.0f}"),
                      Metric("Profiles", len(profiles)), Metric("Sanctions", len(sanctions), "high" if sanctions else "good"),
                      Metric("Capes", len(capes), "accent" if capes else "neutral"), Metric("Known names", len(identity.get("aliases") or []))]
    who = report.section("Identity")
    who.add(KeyValues(rows=[("Username", username), ("Account", "premium" if identity.get("premium") else "offline only"),
                            ("UUID", identity.get("uuid") or "-"), ("Offline UUID", identity.get("offline_uuid", "")),
                            ("Skin model", "slim (Alex)" if identity.get("slim") else "classic (Steve)"), ("Skin SHA-256", identity.get("skin_sha256", "")),
                            ("Tracked since", identity.get("created_at", "")), ("Location", identity.get("location", "")), ("Bio", identity.get("bio", ""))],
                      columns=2))
    if identity.get("socials"):
        who.add(Chips(title="Linked socials", items=[(f"{key}: {value}", "info") for key, value in identity["socials"].items()]))
    looks = [Image(renders[key], caption) for key, caption in (("body", "Current skin"), ("head", "Head"))
             if renders.get(key)] + [Image(cape["image"], f"{cape['provider']} cape") for cape in capes if cape.get("image")]
    if looks:
        report.section("Appearance", intro="Rendered from the live skin and cape textures at collection time.").add(Gallery(images=looks))
    history = identity.get("history") or []
    if history:
        report.section("Name history").add(Timeline(events=[Event(item.get("changed_at") or "original", item.get("username", ""),
                                                                  tone="accent" if index == 0 else "neutral") for index, item in enumerate(history)]))
    skins = identity.get("skins") or []
    if skins:
        report.section("Skin history").add(Table(columns=["First seen", "Texture hash", "Model"], rows=[
            [skin.get("first_seen", ""), skin.get("texture_hash", ""), "slim" if skin.get("slim") else "classic"] for skin in skins[:60]], mono=(1,)))
    if servers:
        played = report.section("Server footprint", intro="Nickname sightings from public server monitoring; offline-mode servers do not prove account ownership.")
        top = sorted(servers, key=lambda record: float(record.get("hours_played") or 0), reverse=True)[:10]
        played.add(Bars(title="Most played", items=[(record.get("name", ""), round(float(record.get("hours_played") or 0), 1), "accent") for record in top if record.get("hours_played")], unit=" h"))
        played.add(Table(columns=["Server", "Address", "Last seen", "Hours", "Online", "Version", "Name"], rows=[
            [r.get("name"), r.get("address"), r.get("last_seen"), r.get("hours_played"), "yes" if r.get("online") else "no" if r.get("online") is False else "",
             r.get("version", "")[:30], r.get("alias")] for r in servers[:300]],
            tones=["good" if r.get("player_present") else "info" if r.get("online") else "neutral" for r in servers[:300]], mono=(1,)))
        present = [r for r in servers if r.get("player_present")]
        if present:
            played.add(Callout(text="Currently online on: " + ", ".join(r.get("name", "") for r in present), tone="good"))
    if profiles:
        section = report.section("Server profiles")
        for hit in profiles:
            fields = [(key, value if isinstance(value, str) else f"{len(value)} entries") for key, value in (hit.get("fields") or {}).items()]
            section.add(KeyValues(title=hit.get("site", ""), rows=[("Profile", hit.get("url", "")), *fields]))
    if sanctions:
        report.section("Sanctions").add(Findings(items=[Finding("high" if item.get("active") else "medium" if item.get("active") is None else "low",
                                                                f"{item.get('network')}: {item.get('kind')} {item.get('reason', '')}"[:220],
                                                                " - ".join(part for part in (item.get("date"), item.get("expires"), item.get("staff")) if part))
                                                        for item in sanctions[:120]]))
    discord = data.get("discord") or []
    if discord:
        report.section("Discord").add(Table(columns=["Discord ID", "Username", "Created", "Source", "Confidence"], rows=[
            [d.get("discord_id"), d.get("global_name") or d.get("username"), d.get("created_at"), d.get("source"), d.get("confidence")] for d in discord],
            tones=[_CONFIDENCE.get(d.get("confidence"), "neutral") for d in discord], mono=(0,)))
    infrastructure = (data.get("network") or {}).get("servers") or []
    if infrastructure:
        section = report.section("Server infrastructure", intro="Most recent servers: hosting, favicon fingerprint and exposed services.")
        icons = [Image(item["icon"], f"{item.get('address')} - favicon {item.get('favicon_hash')}") for item in infrastructure if item.get("icon")]
        section.add(Gallery(images=icons))
        for item in infrastructure:
            exposure = item.get("exposure") or {}
            section.add(KeyValues(title=item.get("address", ""), rows=[("IP", item.get("ip", "")), ("Hostname", item.get("hostname", "")),
                                                                         ("Software", f"{item.get('software', '')} {item.get('version', '')}".strip()),
                                                                         ("Favicon hash", item.get("favicon_hash", "")), ("Shodan", item.get("shodan", "")),
                                                                         ("Open ports", ", ".join(map(str, exposure.get("ports", [])))),
                                                                         ("Known CVEs", ", ".join(exposure.get("vulns", [])[:12]))], columns=1))
    purchases = data.get("purchases") or []
    if purchases:
        report.section("Store purchases").add(Table(columns=["Store", "Item", "Amount", "Date"], rows=[[p.get("store"), p.get("item"), p.get("amount"), p.get("date")] for p in purchases]))
    correlations = data.get("correlations") or []
    if correlations:
        report.section("Correlated accounts", intro="Composite confidence from independent evidence; low-confidence leads need manual review.").add(
            Findings(items=[Finding(_CONFIDENCE.get(c.get("confidence"), "low"), f"{c.get('subject')} - {c.get('relation')}", c.get("evidence", "")) for c in correlations]))
    pivots = data.get("pivots") or []
    if pivots:
        report.section("Manual pivots").add(Table(columns=["Type", "Lead", "Link"], rows=[[p.get("kind"), p.get("label"), p.get("url")] for p in pivots], links=(2,)))
    sources = data.get("sources") or []
    states = Counter(source.get("state") for source in sources)
    coverage = report.section("Source coverage", intro=", ".join(f"{count} {state}" for state, count in states.most_common()))
    coverage.add(Table(columns=["Source", "State", "Detail"], rows=[[s.get("source"), s.get("state"), s.get("detail", "")[:140]] for s in sources],
                       tones=[_STATE_TONE.get(s.get("state"), "high") for s in sources]))
    report.meta = [("Tool", "Minecraft Nickname Search"), ("Query", data.get("query", "")), ("Finished", str(data.get("finished_at", ""))[:19])]
    report.notes.append("Nickname-based sightings on offline-mode servers may belong to different people using the same name.")
    if data.get("cancelled"):
        report.notes.append("The search was cancelled before every module finished.")
    return report
