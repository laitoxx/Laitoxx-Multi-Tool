from __future__ import annotations

import html
import re
from collections.abc import Callable
from typing import Any

from laitoxx import __version__
from laitoxx.shared.brand import SOCIAL_LINKS, brand_svg

from .css_base import BASE, page_css, root_css
from .css_families import family_css
from .model import (
    Bars,
    Block,
    Bullets,
    Callout,
    Chips,
    Findings,
    Gallery,
    KeyValues,
    Report,
    Table,
    Text,
    Timeline,
    normalize_tone,
)
from .styles import ReportStyle, style_for

_URL = re.compile(r"^(https?://\S+)$")
MAX_CELL = 4000


def esc(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        value = "yes" if value else "no"
    elif isinstance(value, float):
        value = f"{value:,.4f}".rstrip("0").rstrip(".") if abs(value) < 1e12 else f"{value:.4g}"
    elif isinstance(value, (list, tuple, set)):
        value = ", ".join(str(item) for item in value)
    elif isinstance(value, dict):
        value = "; ".join(f"{key}: {item}" for key, item in value.items())
    text = str(value)
    if len(text) > MAX_CELL:
        text = text[:MAX_CELL] + " ..."
    return html.escape(text, quote=True)


def _cell(value: Any, link: bool = False) -> str:
    text = esc(value)
    if link and _URL.match(str(value or "")):
        return f'<a href="{text}">{text}</a>'
    return text


def _safe_src(src: str) -> str:
    return src if src.startswith(("data:image/", "https://", "http://", "file:")) else ""


def _kv(block: KeyValues) -> str:
    rows = [(key, value) for key, value in block.rows if value not in (None, "", [], {}, "-")]
    cells = "".join(f'<div class="k">{esc(key)}</div><div class="v">{_cell(value, True)}</div>' for key, value in rows)
    classes = "kv" + (" cols-2" if block.columns == 2 else "") + (" mono" if block.mono else "")
    return f'<div class="{classes}">{cells}</div>'


def _table(block: Table) -> str:
    head = "".join(f'<th class="{"narrow" if column in ("#", "Port", "Status") else ""}">{esc(column)}</th>' for column in block.columns)
    rows = []
    for index, row in enumerate(block.rows):
        tone = normalize_tone(block.tones[index]) if index < len(block.tones) and block.tones[index] else ""
        cells = []
        for position, value in enumerate(row):
            classes = "mono" if position in block.mono else ""
            prefix = f'<span class="tone-dot t-{tone}" style="background:var(--sev)"></span>' if tone and position == 0 else ""
            cells.append(f'<td class="{classes}">{prefix}{_cell(value, position in block.links)}</td>')
        rows.append(f'<tr class="{"t-" + tone if tone else ""}">{"".join(cells)}</tr>')
    note = f'<div class="table-note">{esc(block.note)}</div>' if block.note else ""
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>{note}"


def _findings(block: Findings) -> str:
    items = []
    for item in block.items:
        tone = normalize_tone(item.severity)
        label = item.severity if item.severity and tone != "neutral" else "note"
        detail = f'<span class="detail">{esc(item.detail)}</span>' if item.detail else ""
        items.append(f'<div class="finding t-{tone}"><span class="sev">{esc(label)}</span><div>{esc(item.text)}{detail}</div></div>')
    return f'<div class="findings">{"".join(items)}</div>'


def _chips(block: Chips) -> str:
    return '<div class="chips">' + "".join(
        f'<span class="chip t-{normalize_tone(tone) if tone else "accent"}">{esc(label)}</span>' for label, tone in block.items
    ) + "</div>"


def _bullets(block: Bullets) -> str:
    tag = "ol" if block.ordered else "ul"
    classes = "bullets" + (" mono" if block.mono else "") + (" columns" if len(block.items) > 12 and not block.ordered else "")
    return f'<{tag} class="{classes}">' + "".join(f"<li>{_cell(item, True)}</li>" for item in block.items) + f"</{tag}>"


def _text(block: Text) -> str:
    return f'<pre class="text">{esc(block.text)}</pre>' if block.mono else f'<p class="text">{esc(block.text)}</p>'


def _timeline(block: Timeline) -> str:
    return '<div class="timeline">' + "".join(
        f'<div class="event t-{normalize_tone(event.tone)}"><div class="when">{esc(event.when)}</div>'
        f'<div class="what">{esc(event.label)}</div><div class="detail">{esc(event.detail)}</div></div>'
        for event in block.events
    ) + "</div>"


def _gallery(block: Gallery) -> str:
    figures = []
    for image in block.images:
        src = _safe_src(image.src)
        if not src:
            continue
        caption = _cell(image.link, True) if image.link and not image.caption else esc(image.caption)
        figures.append(f'<figure><img src="{esc(src)}" alt="{esc(image.caption)}"><figcaption>{caption}</figcaption></figure>')
    return f'<div class="gallery{" single" if len(figures) == 1 else ""}">{"".join(figures)}</div>'


def _callout(block: Callout) -> str:
    return f'<div class="callout t-{normalize_tone(block.tone)}">{esc(block.text)}</div>'


def _bars(block: Bars) -> str:
    peak = max((value for _label, value, _tone in block.items), default=0) or 1
    rows = "".join(
        f'<div class="bar t-{normalize_tone(tone) if tone else "accent"}"><span>{esc(label)}</span>'
        f'<span class="track"><span class="fill" style="display:block;width:{max(2, value / peak * 100):.1f}%"></span></span>'
        f'<span class="num">{esc(value)}{esc(block.unit)}</span></div>'
        for label, value, tone in block.items
    )
    return f'<div class="bars">{rows}</div>'


RENDERERS: dict[type, Callable[[Any], str]] = {
    KeyValues: _kv, Table: _table, Findings: _findings, Chips: _chips, Bullets: _bullets, Text: _text,
    Timeline: _timeline, Gallery: _gallery, Callout: _callout, Bars: _bars,
}


def render_block(block: Block) -> str:
    renderer = RENDERERS.get(type(block))
    if renderer is None:
        return ""
    title = f"<h3>{esc(block.title)}</h3>" if block.title else ""
    return f'<div class="block">{title}{renderer(block)}</div>'


def _cover(report: Report, style: ReportStyle, meta_rows: list[tuple[str, str]]) -> str:
    metrics = "".join(
        f'<div class="metric t-{normalize_tone(metric.tone)}"><span class="value{" long" if len(str(metric.value)) > 12 else ""}">{esc(metric.value)}</span>'
        f'<span class="label">{esc(metric.label)}</span>{f"<span class=hint>{esc(metric.hint)}</span>" if metric.hint else ""}</div>'
        for metric in report.metrics[:8]
    )
    meta = "".join(f"<div><dt>{esc(key)}</dt><dd>{esc(value)}</dd></div>" for key, value in meta_rows)
    stamp = f'<div class="stamp">{esc(style.stamp)}</div>' if style.stamp else ""
    hero = f'<img class="hero-image" src="{esc(_safe_src(report.hero_image))}" alt="">' if _safe_src(report.hero_image) else ""
    subject = f'<div class="subject">{esc(report.subject)}</div>' if report.subject else ""
    subtitle = f'<p class="subtitle">{esc(report.subtitle)}</p>' if report.subtitle else ""
    return (
        '<section class="cover"><div class="cover-motif"></div>'
        f'<div class="cover-top"><span class="brand"><span class="brand-mark">{brand_svg()}</span>Laitoxx</span><span class="label">{esc(style.label)}</span></div>'
        f'{stamp}<div class="cover-main"><div class="kicker">{esc(style.label)}</div><h1>{esc(report.title)}</h1>{subject}{subtitle}</div>'
        f'{hero}<div class="metrics m{min(4, max(1, len(report.metrics[:8])))}">{metrics}</div><dl class="cover-meta">{meta}</dl></section>'
    )



def _socials() -> str:
    links = "".join(f'<a class="social" href="{esc(url)}"><b>{esc(name)}</b> {esc(handle)}</a>' for name, handle, url in SOCIAL_LINKS)
    return f'<div class="socials"><span class="socials-brand"><span class="brand-mark">{brand_svg()}</span>Laitoxx</span>{links}</div>'


def render_html(report: Report, style: ReportStyle | None = None) -> str:
    style = style or style_for(report.kind)
    report.prune()
    generated = report.generated_at.strftime("%Y-%m-%d %H:%M UTC%z")
    generated = generated[:-2] + ":" + generated[-2:] if generated[-5:].lstrip("+-").isdigit() else generated
    meta = list(report.meta)
    if not any(key == "Generated" for key, _ in meta):
        meta.append(("Generated", generated))
    meta.append(("Tool version", f"Laitoxx {__version__}"))
    sections = []
    for index, section in enumerate(report.sections, 1):
        intro = f'<p class="sec-intro">{esc(section.intro)}</p>' if section.intro else ""
        body = "".join(render_block(block) for block in section.blocks)
        sections.append(
            f'<section class="sec"><header class="sec-head"><span class="sec-no">{index:02d}</span><h2>{esc(section.title)}</h2></header>{intro}{body}</section>'
        )
    summary = f'<div class="summary">{esc(report.summary)}</div>' if report.summary else ""
    notes = "".join(f"<p>{esc(note)}</p>" for note in report.notes)
    header = f"{style.label} - {report.subject or report.title}"[:120]
    footer = f"Laitoxx report - {generated}"
    css = root_css(style) + BASE + family_css(style.family, style.cover, style.table) + page_css(header, footer)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{esc(report.title)} - {esc(report.subject)}</title><style>{css}</style></head>"
        f'<body class="family-{style.family}"><div class="sheet">{_cover(report, style, meta)}'
        f'<main class="doc">{summary}{"".join(sections)}</main>'
        f'<footer class="end">{notes}{_socials()}<p>Generated by Laitoxx {esc(__version__)} on {esc(generated)}. '
        "Collected from public or locally supplied data; verify findings before acting on them and use only with authorization.</p></footer>"
        "</div></body></html>"
    )
