from __future__ import annotations

import math
import random
from urllib.parse import quote


def _svg(body: str, width: int = 800, height: int = 600) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" preserveAspectRatio="xMidYMid slice">{body}</svg>'


def _grid(color: str) -> str:
    lines = "".join(f'<path d="M{x} 0V600" />' for x in range(0, 801, 40))
    lines += "".join(f'<path d="M0 {y}H800" />' for y in range(0, 601, 40))
    nodes = "".join(
        f'<circle cx="{x}" cy="{y}" r="3" fill="{color}" opacity=".9"/>'
        for x, y in ((520, 120), (600, 200), (680, 160), (560, 320), (720, 280), (640, 400), (760, 440))
    )
    links = '<path d="M520 120L600 200L680 160M600 200L560 320L640 400L760 440M560 320L720 280L680 160" stroke-width="1.5" opacity=".7"/>'
    return _svg(f'<g stroke="{color}" stroke-width=".6" opacity=".22" fill="none">{lines}</g><g stroke="{color}" fill="none">{links}</g>{nodes}')


def _rings(color: str) -> str:
    body = "".join(f'<circle cx="640" cy="260" r="{r}" />' for r in range(40, 420, 38))
    meridians = "".join(f'<ellipse cx="640" cy="260" rx="{rx}" ry="200" />' for rx in (40, 90, 140, 190))
    return _svg(f'<g fill="none" stroke="{color}" stroke-width="1" opacity=".28">{body}</g>'
                f'<g fill="none" stroke="{color}" stroke-width="1.2" opacity=".5">{meridians}<path d="M440 260H840M640 60V460"/></g>')


def _waves(color: str) -> str:
    paths = []
    for index in range(14):
        y = 80 + index * 34
        amplitude = 18 + index * 2
        points = " ".join(f"{x},{y + amplitude * math.sin(x / 70 + index * .6):.1f}" for x in range(0, 821, 20))
        paths.append(f'<polyline points="{points}" opacity="{.15 + index * .03:.2f}"/>')
    return _svg(f'<g fill="none" stroke="{color}" stroke-width="1.4">{"".join(paths)}</g>')


def _radar(color: str) -> str:
    rings = "".join(f'<circle cx="620" cy="300" r="{r}"/>' for r in (60, 130, 200, 270, 340))
    spokes = "".join(
        f'<path d="M620 300L{620 + 360 * math.cos(math.radians(a)):.0f} {300 + 360 * math.sin(math.radians(a)):.0f}"/>'
        for a in range(0, 360, 30)
    )
    rng = random.Random(7)
    blips = "".join(
        f'<circle cx="{620 + d * math.cos(a):.0f}" cy="{300 + d * math.sin(a):.0f}" r="4" fill="{color}"/>'
        for d, a in ((rng.randint(60, 330), rng.uniform(0, 6.28)) for _ in range(9))
    )
    sweep = f'<path d="M620 300L960 300A340 340 0 0 0 860 60Z" fill="{color}" opacity=".12"/>'
    return _svg(f'{sweep}<g fill="none" stroke="{color}" stroke-width="1" opacity=".35">{rings}{spokes}</g>{blips}')


def _hexes(color: str) -> str:
    cells = []
    size = 34
    for row in range(12):
        for column in range(16):
            cx = column * size * 1.5 + 300
            cy = row * size * math.sqrt(3) + (column % 2) * size * math.sqrt(3) / 2
            points = " ".join(
                f"{cx + size * .92 * math.cos(math.radians(60 * k)):.1f},{cy + size * .92 * math.sin(math.radians(60 * k)):.1f}"
                for k in range(6)
            )
            opacity = max(0.04, 0.55 - abs(column - 9) * .07 - abs(row - 5) * .05)
            cells.append(f'<polygon points="{points}" opacity="{opacity:.2f}"/>')
    return _svg(f'<g fill="none" stroke="{color}" stroke-width="1.2">{"".join(cells)}</g>')


def _chain(color: str) -> str:
    links = []
    for index in range(9):
        x, y = 360 + index * 56, 90 + index * 52
        links.append(f'<rect x="{x}" y="{y}" width="96" height="48" rx="24" transform="rotate(35 {x + 48} {y + 24})"/>')
    blocks = "".join(f'<rect x="{80 + i * 92}" y="500" width="70" height="44" rx="6" opacity="{.15 + i * .06:.2f}"/>' for i in range(8))
    return _svg(f'<g fill="none" stroke="{color}" stroke-width="5" opacity=".45">{"".join(links)}</g><g fill="{color}">{blocks}</g>')


def _dots(color: str) -> str:
    rng = random.Random(11)
    dots = "".join(
        f'<circle cx="{rng.randint(260, 800)}" cy="{rng.randint(0, 600)}" r="{rng.choice((1.5, 2.5, 4, 7, 11))}" opacity="{rng.uniform(.1, .5):.2f}"/>'
        for _ in range(140)
    )
    lens = f'<circle cx="610" cy="280" r="150" fill="none" stroke="{color}" stroke-width="10" opacity=".35"/><path d="M716 386L800 470" stroke="{color}" stroke-width="22" stroke-linecap="round" opacity=".35"/>'
    return _svg(f'<g fill="{color}">{dots}</g>{lens}')


def _pixels(color: str) -> str:
    rng = random.Random(3)
    cells = []
    for row in range(15):
        for column in range(20):
            if rng.random() < 0.18 + column * 0.025:
                cells.append(f'<rect x="{column * 40}" y="{row * 40}" width="38" height="38" opacity="{rng.choice((.08, .16, .28, .42)):.2f}"/>')
    return _svg(f'<g fill="{color}">{"".join(cells)}</g>')


def _circuit(color: str) -> str:
    rng = random.Random(5)
    traces = []
    for _ in range(26):
        x, y = rng.randrange(320, 800, 20), rng.randrange(0, 600, 20)
        dx, dy = rng.choice((60, 100, 140)), rng.choice((-80, -40, 40, 80))
        traces.append(f'<path d="M{x} {y}h{dx}l{abs(dy) // 2} {dy}h{dx // 2}"/><circle cx="{x}" cy="{y}" r="4" fill="{color}"/>')
    return _svg(f'<g fill="none" stroke="{color}" stroke-width="2" opacity=".4">{"".join(traces)}</g>')


def _scanlines(color: str) -> str:
    bars = "".join(
        f'<rect x="{300 + (i * 37) % 480}" y="{i * 12}" width="{40 + (i * 53) % 260}" height="5" opacity="{.08 + (i % 5) * .07:.2f}"/>'
        for i in range(50)
    )
    return _svg(f'<g fill="{color}">{bars}</g>')


def _lattice(color: str) -> str:
    body = "".join(f'<path d="M{x} 0L{x - 600} 600M{x - 600} 0L{x} 600"/>' for x in range(300, 1500, 60))
    return _svg(f'<g stroke="{color}" stroke-width="1" opacity=".22" fill="none">{body}</g>')


def _brackets(color: str) -> str:
    rng = random.Random(9)
    glyphs = ("{ }", "( )", "[ ]", "=>", "fn", "end", "local", "0x1f", "::")
    words = "".join(
        f'<text x="{rng.randint(300, 760)}" y="{rng.randint(20, 590)}" font-size="{rng.choice((14, 18, 24, 34))}" opacity="{rng.uniform(.12, .45):.2f}">{glyph}</text>'
        for glyph in (rng.choice(glyphs) for _ in range(46))
    )
    return _svg(f'<g fill="{color}" font-family="monospace">{words}</g>')


def _query(color: str) -> str:
    bars = "".join(
        f'<rect x="330" y="{60 + i * 64}" width="{420 - (i * 47) % 200}" height="34" rx="17" opacity="{.1 + (i % 4) * .08:.2f}"/>'
        for i in range(8)
    )
    glass = f'<circle cx="300" cy="300" r="70" fill="none" stroke="{color}" stroke-width="12" opacity=".35"/><path d="M350 350L400 400" stroke="{color}" stroke-width="16" stroke-linecap="round" opacity=".35"/>'
    return _svg(f'<g fill="{color}">{bars}</g>{glass}')


MOTIFS = {
    "grid": _grid, "rings": _rings, "waves": _waves, "radar": _radar, "hexes": _hexes, "chain": _chain,
    "dots": _dots, "pixels": _pixels, "circuit": _circuit, "scanlines": _scanlines, "lattice": _lattice,
    "brackets": _brackets, "query": _query,
}


def motif_uri(name: str, color: str) -> str:
    builder = MOTIFS.get(name, _lattice)
    return "data:image/svg+xml;charset=utf-8," + quote(builder(color), safe="")
