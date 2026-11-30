from __future__ import annotations

from dataclasses import dataclass, replace

SERIF = "Georgia, 'Iowan Old Style', 'Palatino Linotype', 'Times New Roman', serif"
SANS = "'Segoe UI', 'Inter', 'Helvetica Neue', Arial, sans-serif"
MONO = "'Cascadia Mono', 'JetBrains Mono', Consolas, 'Courier New', monospace"
CONDENSED = "'Bahnschrift', 'Segoe UI Semibold', 'Arial Narrow', Arial, sans-serif"


@dataclass(frozen=True)
class ReportStyle:
    family: str
    label: str
    accent: str
    accent2: str
    cover_bg: str
    cover_ink: str
    paper: str = "#ffffff"
    ink: str = "#18202c"
    muted: str = "#5b6676"
    rule: str = "#dde3ea"
    motif: str = "lattice"
    heading_font: str = SANS
    body_font: str = SANS
    label_font: str = MONO
    stamp: str = ""
    radius: int = 10
    table: str = "zebra"
    cover: str = "band"


# I define one base per visual family; each tool below then receives its own palette, motif and label.
FAMILIES = {
    "dossier": ReportStyle("dossier", "Investigation dossier", "#9f1d20", "#3d3a33", "#f3ede0", "#2b2620",
                           paper="#fcfaf5", ink="#231f1a", muted="#6d6458", rule="#e2d9c8", motif="dots",
                           heading_font=SERIF, body_font=SERIF, label_font=MONO, stamp="CASE FILE",
                           radius=2, table="ruled", cover="dossier"),
    "console": ReportStyle("console", "Network intelligence", "#22d3ee", "#a3e635", "#0b1220", "#e2f3ff",
                           ink="#111827", muted="#5a6472", rule="#e3e8ef", motif="grid", heading_font=CONDENSED,
                           label_font=MONO, radius=4, table="grid", cover="terminal"),
    "audit": ReportStyle("audit", "Security assessment", "#2563eb", "#f59e0b", "#0f172a", "#f8fafc",
                         motif="lattice", heading_font=SANS, radius=12, table="zebra", cover="band"),
    "ledger": ReportStyle("ledger", "On-chain investigation", "#14b8a6", "#38bdf8", "#04131c", "#d9fbf6",
                          paper="#fbfefe", ink="#0d1f26", muted="#4f6670", rule="#d5e7ea", motif="chain",
                          heading_font=CONDENSED, label_font=MONO, radius=6, table="ledger", cover="split"),
    "lab": ReportStyle("lab", "Forensic laboratory report", "#7c3aed", "#ec4899", "#faf7ff", "#2a1b4a",
                       paper="#ffffff", ink="#1f1534", muted="#6b5f80", rule="#e7e0f3", motif="dots",
                       heading_font=SANS, label_font=MONO, radius=14, table="zebra", cover="specimen"),
    "vault": ReportStyle("vault", "Cryptographic analysis", "#10b981", "#facc15", "#03140f", "#d1fae5",
                         paper="#ffffff", ink="#0b1f17", muted="#4d6a5e", rule="#d6eadf", motif="hexes",
                         heading_font=CONDENSED, label_font=MONO, radius=6, table="grid", cover="terminal"),
    "blocky": ReportStyle("blocky", "Player intelligence", "#5d9b2f", "#8b5a2b", "#1d2b12", "#f0f7e6",
                          paper="#fbfcf7", ink="#1c2414", muted="#5f6b52", rule="#dfe6d2", motif="pixels",
                          heading_font=MONO, body_font=SANS, label_font=MONO, radius=0, table="blocky", cover="pixel"),
    "plugin": ReportStyle("plugin", "Plugin output", "#6366f1", "#06b6d4", "#111033", "#eef0ff",
                          motif="brackets", heading_font=SANS, label_font=MONO, radius=10, table="zebra", cover="band"),
    "search": ReportStyle("search", "Search intelligence", "#1d4ed8", "#16a34a", "#eef4ff", "#0f1f44",
                          paper="#ffffff", motif="query", heading_font=SANS, radius=16, table="zebra", cover="light"),
}


def _style(family: str, **changes) -> ReportStyle:
    return replace(FAMILIES[family], **changes)


STYLES: dict[str, ReportStyle] = {
    "check_ip": _style("console", label="IP address intelligence", accent="#22d3ee", accent2="#818cf8", motif="rings"),
    "mac_lookup": _style("console", label="Wireless device location", accent="#a3e635", accent2="#22d3ee",
                         cover_bg="#0d1408", motif="waves"),
    "cidr": _style("console", label="Subnet plan", accent="#38bdf8", accent2="#f472b6", cover_bg="#0a1020", motif="grid"),
    "masscan": _style("console", label="Port discovery", accent="#fb923c", accent2="#facc15", cover_bg="#140d06",
                      motif="radar"),
    "domain_intel": _style("audit", label="Domain intelligence", accent="#0ea5e9", accent2="#6366f1", cover_bg="#082032",
                           motif="rings"),
    "http_inspector": _style("audit", label="HTTP inspection", accent="#ef4444", accent2="#0ea5e9", cover_bg="#1a0b0b",
                             motif="scanlines"),
    "tech_detector": _style("audit", label="Technology fingerprint", accent="#8b5cf6", accent2="#22c55e",
                            cover_bg="#130f26", motif="circuit"),
    "cms_audit": _style("audit", label="CMS exposure audit", accent="#f97316", accent2="#0ea5e9", cover_bg="#1c1006",
                        motif="lattice"),
    "web_security": _style("audit", label="Web security checks", accent="#e11d48", accent2="#f59e0b", cover_bg="#1a0710",
                           motif="hexes"),
    "web_crawler": _style("audit", label="Website crawl", accent="#0d9488", accent2="#a855f7", cover_bg="#04201d",
                          motif="grid", table="ruled"),
    "advanced_web_scanner": _style("audit", label="Attack surface assessment", accent="#dc2626", accent2="#2563eb",
                                   cover_bg="#0b0f1a", motif="radar", cover="band"),
    "email_osint": _style("dossier", label="Email address dossier", accent="#1e40af", stamp="EMAIL"),
    "phone_osint": _style("dossier", label="Phone number dossier", accent="#0f766e", stamp="PHONE"),
    "person_search": _style("dossier", label="Person dossier", accent="#9f1d20", stamp="SUBJECT"),
    "username_osint": _style("dossier", label="Online identity dossier", accent="#6d28d9", motif="grid", stamp="ALIAS"),
    "image_search": _style("lab", label="Image intelligence", accent="#db2777", accent2="#7c3aed", motif="dots"),
    "metadata_viewer": _style("lab", label="File metadata examination", accent="#7c3aed", accent2="#0ea5e9", motif="scanlines"),
    "steganography": _style("lab", label="Steganography examination", accent="#9333ea", accent2="#14b8a6", motif="pixels"),
    "ioc_extractor": _style("lab", label="Indicator extraction", accent="#c026d3", accent2="#f97316", motif="circuit"),
    "text_hasher": _style("vault", label="Digest computation", accent="#10b981", motif="hexes"),
    "hash_identifier": _style("vault", label="Hash type identification", accent="#22c55e", accent2="#38bdf8",
                              cover_bg="#04140a", motif="lattice"),
    "rainbow_table": _style("vault", label="Rainbow table generation", accent="#f472b6", accent2="#a78bfa",
                            cover_bg="#16061a", motif="waves"),
    "jwt_analyzer": _style("vault", label="JSON Web Token analysis", accent="#d946ef", accent2="#22d3ee",
                           cover_bg="#12051a", motif="circuit"),
    "text_cipher": _style("vault", label="Text transformation", accent="#eab308", accent2="#10b981", cover_bg="#141003",
                          motif="brackets"),
    "password_generator": _style("vault", label="Password generation", accent="#34d399", accent2="#fbbf24", motif="hexes"),
    "cognipass": _style("vault", label="Targeted password candidates", accent="#2dd4bf", accent2="#f472b6",
                        cover_bg="#031414", motif="dots"),
    "regex_tester": _style("plugin", label="Regular expression test", accent="#0891b2", accent2="#a855f7", motif="brackets"),
    "google_osint": _style("search", label="Search query plan", accent="#2563eb", accent2="#ea4335"),
    "database_search": _style("search", label="Local database search", accent="#7c2d12", accent2="#0f766e",
                              cover_bg="#fdf3ec", cover_ink="#3b1a0a", motif="lattice"),
    "tongue": _style("ledger", label="TON and Telegram investigation", accent="#0098ea", accent2="#14b8a6"),
    "minecraft": _style("blocky", label="Minecraft player dossier"),
    "lua_plugin": FAMILIES["plugin"],
}


def style_for(kind: str) -> ReportStyle:
    return STYLES.get(kind, FAMILIES["audit"])
