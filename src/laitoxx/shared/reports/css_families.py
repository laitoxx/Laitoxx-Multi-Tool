from __future__ import annotations

COVERS = {
    "dossier": """
.cover { background: linear-gradient(90deg, var(--accent) 0 9mm, transparent 9mm), var(--cover-bg); padding-left: 26mm; }
.cover::before { content: ""; position: absolute; top: 0; left: 40mm; width: 62mm; height: 12mm; background: #e7dcc4;
  border-radius: 0 0 6px 6px; box-shadow: inset 0 -2px 0 rgba(0,0,0,.06); }
.cover-motif { opacity: .22; filter: grayscale(1); }
.cover h1 { font-style: italic; font-weight: 700; }
.cover .kicker { color: var(--accent); }
.subject { font-family: var(--label); border-bottom: 2px dashed var(--accent); display: inline-block; padding-bottom: 2mm; }
.metric { background: #fffdf8; border: 1px solid #d7ccb6; color: var(--ink); box-shadow: 2px 2px 0 #e2d7c1; }
.metric.t-critical .value, .metric.t-high .value { color: var(--accent); }
.metric.t-good .value { color: #2f6b3b; }
.metric.t-medium .value { color: #9a5b0b; }
.stamp { font-family: var(--label); border-width: 4px; border-style: double; }
.cover-meta { border-top-color: #cbbf9f; }
""",
    "terminal": """
.cover { background: radial-gradient(circle at 85% 20%, color-mix(in srgb, var(--accent) 22%, transparent), transparent 55%), var(--cover-bg); }
.cover-motif { opacity: .9; }
.cover .kicker::before { content: "$ "; color: var(--accent2); }
.cover h1 { font-family: var(--heading); text-transform: uppercase; letter-spacing: .02em; }
.subject { color: var(--accent); text-shadow: 0 0 18px color-mix(in srgb, var(--accent) 45%, transparent); }
.metric { background: rgba(0,0,0,.35); border: 1px solid color-mix(in srgb, var(--accent) 45%, transparent); border-radius: 3px;
  box-shadow: inset 0 0 0 1px rgba(255,255,255,.03), 0 0 22px color-mix(in srgb, var(--accent) 12%, transparent); }
.metric .value { font-family: var(--label); }
.cover-meta { font-family: var(--label); border-top: 1px dashed color-mix(in srgb, var(--accent) 50%, transparent); }
""",
    "band": """
.cover { background: linear-gradient(180deg, var(--cover-bg) 0 64%, var(--paper) 64%); }
.cover-motif { bottom: 36%; opacity: .85; }
.cover-main { margin-top: 44mm; }
.metrics { margin-top: auto; }
.metric { background: var(--paper); color: var(--ink); border: 1px solid var(--rule); box-shadow: 0 6px 20px rgba(15,23,42,.08); }
.metric.t-critical .value, .metric.t-high .value { color: var(--high); }
.metric.t-medium .value { color: var(--medium); }
.metric.t-good .value { color: var(--good); }
.cover-meta { color: var(--ink); border-top-color: var(--rule); }
""",
    "split": """
.cover { background: linear-gradient(90deg, var(--cover-bg) 0 42%, var(--paper) 42%); color: var(--ink); }
.cover-motif { right: 58%; opacity: .9; background-position: center; }
.cover-top { color: var(--cover-ink); }
.cover-top .label { color: var(--muted); }
.cover-main { margin-left: 44%; }
.cover-main .kicker { color: var(--accent); }
.metrics[class] { margin-left: 44%; grid-template-columns: repeat(2, 1fr); }
.metric { background: color-mix(in srgb, var(--accent) 8%, var(--paper)); border: 1px solid var(--rule); color: var(--ink); border-radius: 4px; }
.metric .value { font-family: var(--label); color: var(--accent); }
.cover-meta { margin-left: 44%; grid-template-columns: 1fr; }
.hero-image { margin-left: 44%; border-radius: 50%; }
""",
    "specimen": """
.cover { background: radial-gradient(circle at 80% 15%, color-mix(in srgb, var(--accent2) 20%, transparent), transparent 50%),
  radial-gradient(circle at 10% 90%, color-mix(in srgb, var(--accent) 18%, transparent), transparent 50%), var(--cover-bg); }
.cover-motif { opacity: .55; }
.cover-main { background: rgba(255,255,255,.88); border-radius: 22px; padding: 10mm; box-shadow: 0 20px 50px rgba(76,29,149,.14);
  border: 1px solid var(--rule); }
.cover .kicker { display: inline-block; background: var(--accent); color: #fff; padding: 1mm 3mm; border-radius: 999px; }
.metric { background: #fff; color: var(--ink); border: 1px solid var(--rule); border-top: 4px solid var(--accent); }
.metric:nth-child(even) { border-top-color: var(--accent2); }
.metric.t-critical .value, .metric.t-high .value { color: var(--high); }
.metric.t-good .value { color: var(--good); }
""",
    "pixel": """
.cover { background: linear-gradient(180deg, var(--accent) 0 10mm, var(--accent2) 10mm 16mm, transparent 16mm), var(--cover-bg); }
.cover-top { margin-top: 6mm; }
.cover h1 { text-transform: uppercase; font-size: 30pt; letter-spacing: .04em; text-shadow: 3px 3px 0 rgba(0,0,0,.45); }
.subject { display: inline-block; background: rgba(0,0,0,.45); padding: 2mm 4mm; border: 3px solid var(--accent);
  box-shadow: 4px 4px 0 rgba(0,0,0,.5); }
.metric { border-radius: 0; background: #2b3d1b; border: 3px solid #0c1405;
  box-shadow: inset -4px -4px 0 rgba(0,0,0,.35), inset 4px 4px 0 rgba(255,255,255,.12); }
.metric .value { font-family: var(--label); color: #b6e57a; }
.hero-image { border-radius: 0; image-rendering: pixelated; border: 4px solid #0c1405; box-shadow: 6px 6px 0 rgba(0,0,0,.45); width: 56mm; height: 56mm; object-fit: contain; }
.brand-mark { color: #b6e57a; }
.gallery img { image-rendering: pixelated; background: #e9efdf; border-radius: 0; border: 3px solid var(--ink); }
""",
    "light": """
.cover { color: var(--cover-ink); }
.cover-motif { opacity: .6; }
.subject { display: inline-block; background: #fff; border: 1px solid #c9d7f2; border-radius: 999px; padding: 3mm 7mm;
  box-shadow: 0 6px 18px rgba(29,78,216,.12); font-family: var(--body); }
.metric { background: #fff; border: 1px solid #d6e2f8; color: var(--ink); border-radius: 14px; }
.metric .value { color: var(--accent); }
""",
}

TABLES = {
    "zebra": """
thead th { background: var(--ink); color: var(--paper); }
tbody tr:nth-child(even) td { background: color-mix(in srgb, var(--ink) 4%, var(--paper)); }
table { border-radius: var(--radius); overflow: hidden; }
""",
    "ruled": """
thead th { border-bottom: 2px solid var(--ink); color: var(--ink); }
tbody td { border-bottom: 1px solid var(--rule); }
""",
    "grid": """
table { border: 1px solid var(--rule); }
thead th { background: color-mix(in srgb, var(--accent) 14%, var(--paper)); color: var(--ink); border: 1px solid var(--rule); }
td { border: 1px solid var(--rule); font-family: var(--label); font-size: 8.5pt; }
""",
    "ledger": """
thead th { background: var(--cover-bg); color: var(--cover-ink); }
tbody td { border-bottom: 1px dashed var(--rule); }
tbody tr:nth-child(4n) td { border-bottom: 1px solid var(--accent); }
td.mono { color: #0f5f6b; }
""",
    "blocky": """
table { border: 3px solid var(--ink); }
thead th { background: var(--accent); color: #fff; border-bottom: 3px solid var(--ink); }
tbody tr:nth-child(even) td { background: #eef3e4; }
td { border-bottom: 1px solid #cbd6b7; }
""",
}

HEADINGS = {
    "dossier": ".sec-head { border-bottom: 1px solid var(--ink); } .sec-head h2 { font-style: italic; } .sec-no::before { content: \"\\00a7 \"; }",
    "console": ".sec-head { border-bottom: 2px solid var(--accent); } .sec-head h2 { text-transform: uppercase; letter-spacing: .03em; }",
    "vault": ".sec-head { border-bottom: 2px solid var(--accent); } .sec-head h2 { text-transform: uppercase; letter-spacing: .03em; }",
    "ledger": ".sec-head { border-bottom: 3px double var(--accent); } .sec-no { background: var(--accent); color: #fff; padding: 0 5px; }",
    "lab": ".sec-head { border-bottom: none; background: linear-gradient(90deg, color-mix(in srgb, var(--accent) 12%, var(--paper)), transparent); padding: 2mm 3mm; border-radius: var(--radius); }",
    "blocky": ".sec-head { border-bottom: 4px solid var(--accent); box-shadow: 0 4px 0 var(--accent2); } .sec-head h2 { text-transform: uppercase; font-size: 13pt; }",
    "search": ".sec-head { border-bottom: 2px solid var(--accent); } .sec-no { background: var(--accent); color: #fff; border-radius: 999px; padding: 0 7px; }",
}


def family_css(family: str, cover: str, table: str) -> str:
    return COVERS.get(cover, COVERS["band"]) + TABLES.get(table, TABLES["zebra"]) + HEADINGS.get(family, "")
