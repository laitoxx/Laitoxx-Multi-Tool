from __future__ import annotations

from .motifs import motif_uri
from .styles import ReportStyle

_SEVERITY = """
  --critical:#991b1b; --critical-bg:#fde8e8; --high:#dc2626; --high-bg:#fdecec;
  --medium:#b45309; --medium-bg:#fdf3e1; --low:#1d4ed8; --low-bg:#e8effd;
  --info:#475569; --info-bg:#eef2f6; --good:#047857; --good-bg:#e3f6ee;
  --neutral:#4b5563; --neutral-bg:#f1f3f5;
"""

BASE = """
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; background: #d9dde3; color: var(--ink); font: 10.5pt/1.55 var(--body); }
a { color: var(--accent); text-decoration: none; word-break: break-all; }
.sheet { width: 210mm; margin: 24px auto; background: var(--paper); box-shadow: 0 10px 40px rgba(15,23,42,.18); }
.cover { position: relative; min-height: 297mm; overflow: hidden; display: flex; flex-direction: column;
  padding: 22mm 18mm 16mm; background: var(--cover-bg); color: var(--cover-ink); }
.cover-motif { position: absolute; inset: 0; background: var(--motif) right center / cover no-repeat; pointer-events: none; }
.cover > *:not(.cover-motif):not(.stamp) { position: relative; }
.cover-top { display: flex; justify-content: space-between; align-items: center; font: 600 8.5pt var(--label);
  letter-spacing: .22em; text-transform: uppercase; }
.brand { display: inline-flex; align-items: center; gap: 8px; }
.brand-mark { width: 24px; height: 24px; display: inline-flex; color: var(--accent); }
.brand-mark svg { width: 100%; height: 100%; stroke-width: 1.4; }
.socials { display: flex; flex-wrap: wrap; align-items: center; gap: 2mm 3mm; margin: 6mm 0 3mm; padding: 4mm 0 0;
  border-top: 2px solid var(--accent); break-inside: avoid; }
.socials-brand { display: inline-flex; align-items: center; gap: 6px; font: 700 10pt var(--label); letter-spacing: .2em;
  text-transform: uppercase; color: var(--ink); margin-right: 3mm; }
.social { padding: 1.2mm 3mm; border-radius: 999px; border: 1px solid var(--rule); color: var(--ink); font-size: 8.5pt;
  background: color-mix(in srgb, var(--accent) 6%, var(--paper)); }
.social b { color: var(--accent); font-weight: 700; margin-right: 2px; }
.cover-main { margin-top: auto; max-width: 150mm; }
.kicker { font: 600 9pt var(--label); letter-spacing: .3em; text-transform: uppercase; color: var(--accent); }
.cover h1 { font: 700 34pt/1.08 var(--heading); margin: 8px 0 14px; letter-spacing: -.01em; }
.subject { font: 600 15pt/1.3 var(--label); word-break: break-all; }
.subtitle { margin: 10px 0 0; font-size: 11pt; opacity: .82; max-width: 130mm; }
.hero-image { width: 46mm; height: 46mm; object-fit: cover; border-radius: var(--radius); border: 3px solid var(--accent);
  margin-top: 10mm; image-rendering: auto; background: rgba(255,255,255,.08); }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(36mm, 1fr)); gap: 4mm; margin-top: 12mm; }
.metrics.m1 { grid-template-columns: minmax(0, 60mm); } .metrics.m2 { grid-template-columns: repeat(2, 1fr); }
.metrics.m3 { grid-template-columns: repeat(3, 1fr); } .metrics.m4 { grid-template-columns: repeat(4, 1fr); }
.metric { padding: 4mm 4.5mm; border-radius: var(--radius); background: rgba(255,255,255,.08);
  border: 1px solid rgba(255,255,255,.16); }
.metric .value { display: block; font: 700 19pt/1.1 var(--heading); word-break: break-word; }
.metric .value.long { font-size: 12.5pt; line-height: 1.25; }
th.narrow { width: 14mm; white-space: nowrap; }
.metric .label { display: block; margin-top: 4px; font: 600 7.5pt var(--label); letter-spacing: .12em; text-transform: uppercase; opacity: .78; }
.metric .hint { display: block; font-size: 7.5pt; opacity: .7; margin-top: 2px; }
.metric.t-critical .value, .metric.t-high .value { color: #fb7185; }
.metric.t-medium .value { color: #fbbf24; }
.metric.t-good .value { color: #34d399; }
.metric.t-accent .value { color: var(--accent); }
.cover-meta { margin-top: 10mm; display: grid; grid-template-columns: repeat(2, 1fr); gap: 2mm 10mm;
  font-size: 8.5pt; border-top: 1px solid rgba(127,127,127,.35); padding-top: 5mm; }
.cover-meta div { display: flex; gap: 8px; }
.cover-meta dt { font: 600 7.5pt var(--label); letter-spacing: .12em; text-transform: uppercase; opacity: .7; min-width: 24mm; }
.cover-meta dd { margin: 0; word-break: break-all; }
.stamp { position: absolute; right: 18mm; top: 34mm; padding: 6px 14px; border: 3px solid var(--accent);
  color: var(--accent); font: 700 13pt var(--label); letter-spacing: .25em; transform: rotate(-8deg); opacity: .85; }
.doc { padding: 16mm 18mm 18mm; }
.summary { font-size: 11.5pt; line-height: 1.6; padding: 5mm 6mm; border-left: 4px solid var(--accent);
  background: color-mix(in srgb, var(--accent) 6%, var(--paper)); border-radius: 0 var(--radius) var(--radius) 0; margin-bottom: 8mm; }
.sec { margin-bottom: 9mm; }
.sec-head { display: flex; align-items: baseline; gap: 10px; border-bottom: 2px solid var(--ink); padding-bottom: 2mm; margin-bottom: 4mm;
  break-after: avoid; page-break-after: avoid; }
.sec-no { font: 700 9pt var(--label); color: var(--accent); letter-spacing: .1em; }
.sec-head h2 { margin: 0; font: 700 16pt/1.2 var(--heading); }
.sec-intro { color: var(--muted); margin: 0 0 4mm; }
.block { margin: 0 0 5mm; break-inside: auto; }
.block > h3 { font: 700 9pt var(--label); letter-spacing: .14em; text-transform: uppercase; color: var(--muted);
  margin: 0 0 2.5mm; break-after: avoid; page-break-after: avoid; }
.kv { display: grid; grid-template-columns: minmax(34mm, max-content) 1fr; border-top: 1px solid var(--rule); }
.kv.cols-2 { grid-template-columns: minmax(28mm, max-content) 1fr minmax(28mm, max-content) 1fr; }
.kv > div { padding: 2mm 3mm; border-bottom: 1px solid var(--rule); break-inside: avoid; }
.kv .k { color: var(--muted); font: 600 8.5pt var(--label); letter-spacing: .04em; }
.kv .v { word-break: break-word; }
.kv.mono .v, .mono { font-family: var(--label); font-size: 9pt; }
table { width: 100%; border-collapse: collapse; font-size: 9pt; }
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th { text-align: left; font: 700 7.5pt var(--label); letter-spacing: .1em; text-transform: uppercase; padding: 2.2mm 2.5mm; }
td { padding: 2mm 2.5mm; vertical-align: top; word-break: break-word; }
td.mono { word-break: break-all; }
.table-note { font-size: 8pt; color: var(--muted); margin-top: 1.5mm; }
.tone-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; vertical-align: middle; }
.findings { display: grid; gap: 2mm; }
.finding { display: grid; grid-template-columns: 22mm 1fr; gap: 3mm; padding: 2.5mm 3mm; border-radius: var(--radius);
  border-left: 4px solid var(--sev); background: var(--sev-bg); break-inside: avoid; }
.finding .sev { font: 700 7.5pt var(--label); letter-spacing: .1em; text-transform: uppercase; color: var(--sev); padding-top: 1px; }
.finding .detail { display: block; color: var(--muted); font-size: 8.5pt; margin-top: 1mm; word-break: break-word; }
.chips { display: flex; flex-wrap: wrap; gap: 2mm; }
.chip { padding: 1mm 3mm; border-radius: 999px; font-size: 8.5pt; background: var(--sev-bg); color: var(--sev);
  border: 1px solid color-mix(in srgb, var(--sev) 30%, transparent); }
ul.bullets, ol.bullets { margin: 0; padding-left: 6mm; }
ul.bullets li, ol.bullets li { margin: .6mm 0; word-break: break-word; }
ul.bullets.columns { columns: 2; column-gap: 10mm; }
.text { white-space: pre-wrap; word-break: break-word; }
pre.text { font: 8.5pt/1.5 var(--label); background: color-mix(in srgb, var(--ink) 4%, var(--paper)); padding: 3mm 4mm;
  border-radius: var(--radius); border: 1px solid var(--rule); margin: 0; }
.callout { padding: 3mm 4mm; border-radius: var(--radius); background: var(--sev-bg); color: var(--ink); border: 1px solid var(--sev); }
.timeline { position: relative; margin-left: 3mm; border-left: 2px solid var(--rule); padding-left: 6mm; }
.event { position: relative; margin-bottom: 3mm; break-inside: avoid; }
.event::before { content: ""; position: absolute; left: -8.2mm; top: 1.4mm; width: 9px; height: 9px; border-radius: 50%;
  background: var(--sev); border: 2px solid var(--paper); box-shadow: 0 0 0 1px var(--sev); }
.event .when { font: 600 8pt var(--label); color: var(--muted); }
.event .what { font-weight: 600; }
.event .detail { color: var(--muted); font-size: 9pt; }
.gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(38mm, 1fr)); gap: 4mm; }
.gallery figure { margin: 0; break-inside: avoid; }
.gallery img { width: 100%; height: 38mm; object-fit: contain; border-radius: var(--radius); border: 1px solid var(--rule); background: #f3f4f6; }
.gallery.single { grid-template-columns: 1fr; }
.gallery.single img { height: auto; max-height: 170mm; object-fit: contain; }
.gallery figcaption { font-size: 8pt; color: var(--muted); margin-top: 1mm; word-break: break-word; }
.bars { display: grid; gap: 2mm; }
.bar { display: grid; grid-template-columns: 42mm 1fr 18mm; gap: 3mm; align-items: center; font-size: 9pt; break-inside: avoid; }
.bar .track { height: 9px; border-radius: 9px; background: color-mix(in srgb, var(--ink) 8%, var(--paper)); overflow: hidden; }
.bar .fill { height: 100%; background: var(--sev); border-radius: 9px; }
.bar .num { text-align: right; font-family: var(--label); font-size: 8.5pt; }
.end { padding: 0 18mm 14mm; color: var(--muted); font-size: 8pt; }
.end p { border-top: 1px solid var(--rule); padding-top: 3mm; margin: 0; }
.t-critical { --sev: var(--critical); --sev-bg: var(--critical-bg); }
.t-high { --sev: var(--high); --sev-bg: var(--high-bg); }
.t-medium { --sev: var(--medium); --sev-bg: var(--medium-bg); }
.t-low { --sev: var(--low); --sev-bg: var(--low-bg); }
.t-info { --sev: var(--info); --sev-bg: var(--info-bg); }
.t-good { --sev: var(--good); --sev-bg: var(--good-bg); }
.t-neutral { --sev: var(--neutral); --sev-bg: var(--neutral-bg); }
.t-accent { --sev: var(--accent); --sev-bg: color-mix(in srgb, var(--accent) 10%, var(--paper)); }
@media print {
  body, .sheet { background: #fff; }
  .sheet { width: auto; margin: 0; box-shadow: none; }
  .cover { min-height: 0; height: 268mm; border-radius: max(var(--radius), 4mm); padding: 16mm 14mm 12mm;
    break-after: page; page-break-after: always; }
  .stamp { right: 14mm; top: 26mm; }
  .doc { padding: 0 1mm; }
  .end { padding: 0 1mm; margin-top: 8mm; }
}
@media screen and (max-width: 820px) {
  .sheet { width: auto; margin: 0; }
  .cover, .doc { padding: 18px 16px; }
  .cover { min-height: auto; }
  .kv, .kv.cols-2 { grid-template-columns: 1fr; }
  .cover-meta { grid-template-columns: 1fr; }
  table { display: block; overflow-x: auto; }
}
"""


def _css_string(value: str) -> str:
    # I hex-escape unsafe characters because collected text inside a style element could otherwise close it and inject markup.
    safe = []
    for character in str(value).replace("\n", " "):
        if character.isalnum() and ord(character) < 128 or character in " .,:;-_/@#()[]+=!?%&":
            safe.append(character)
        else:
            safe.append(f"\\{ord(character):x} ")
    return '"' + "".join(safe) + '"'


def root_css(style: ReportStyle) -> str:
    return (
        ":root {"
        f" --accent:{style.accent}; --accent2:{style.accent2}; --ink:{style.ink}; --muted:{style.muted};"
        f" --rule:{style.rule}; --paper:{style.paper}; --cover-bg:{style.cover_bg}; --cover-ink:{style.cover_ink};"
        f" --heading:{style.heading_font}; --body:{style.body_font}; --label:{style.label_font};"
        f" --radius:{style.radius}px; --motif:url(\"{motif_uri(style.motif, style.accent)}\");"
        f"{_SEVERITY}}}"
    )


def page_css(header: str, footer: str) -> str:
    return (
        "@page { size: A4; margin: 14mm;"
        f" @top-left {{ content: {_css_string(header)}; font: 7.5pt sans-serif; color: #7a8594; }}"
        f" @bottom-left {{ content: {_css_string(footer)}; font: 7.5pt sans-serif; color: #7a8594; }}"
        ' @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 7.5pt sans-serif; color: #7a8594; } }'
        " @page :first { @top-left { content: none; } @bottom-left { content: none; } @bottom-right { content: none; } }"
    )
