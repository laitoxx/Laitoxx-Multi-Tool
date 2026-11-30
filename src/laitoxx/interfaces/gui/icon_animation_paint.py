import math
from functools import lru_cache

from PyQt6.QtCore import QByteArray, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtSvg import QSvgRenderer

from .tool_icon_catalog import motion_for
from .vector_icons import svg_markup

DRAW_STEPS = 24


@lru_cache(maxsize=160)
def _renderer(name, color):
    return QSvgRenderer(QByteArray(svg_markup(name, color).encode()))


@lru_cache(maxsize=256)
def _dashed(name, color, step):
    # I approximate a stroke draw-on effect with a long dash whose offset shrinks as the animation advances.
    markup = svg_markup(name, color).replace("<svg ", f'<svg stroke-dasharray="64 64" stroke-dashoffset="{64 * (1 - step / DRAW_STEPS):.1f}" ', 1)
    return QSvgRenderer(QByteArray(markup.encode()))


def _base(painter, name, color):
    _renderer(name, color).render(painter, QRectF(0, 0, 24, 24))


def _around(painter, x, y, rotate=0.0, scale_x=1.0, scale_y=None):
    painter.translate(x, y)
    if rotate:
        painter.rotate(rotate)
    painter.scale(scale_x, scale_x if scale_y is None else scale_y)
    painter.translate(-x, -y)


TRANSFORMS = {
    "ring": lambda p, t, k: _around(p, 12, 12, math.sin(t * math.pi * 10) * 16 * k, 1 - 0.08 * k),
    "turn": lambda p, t, k: _around(p, 12, 12, 40 * math.sin(t * 2 * math.pi) * k, 1 - 0.1 * k),
    "spin": lambda p, t, k: _around(p, 12, 12, 360 * (1 - (1 - t) ** 3)),
    "radar": lambda p, t, k: None,
    "hash": lambda p, t, k: _around(p, 12, 12, 12 * math.sin(t * 4 * math.pi) * k),
    "shake": lambda p, t, k: p.translate(2.2 * math.sin(t * math.pi * 8) * k, 0),
    "tilt": lambda p, t, k: _around(p, 12, 21, -14 * math.sin(t * math.pi * 2) * k),
    "bounce": lambda p, t, k: p.translate(0, -4 * abs(math.sin(t * math.pi * 2)) * k),
    "beat": lambda p, t, k: _around(p, 12, 12, 0, 1 + 0.18 * abs(math.sin(t * math.pi * 3))),
    "pop": lambda p, t, k: _around(p, 12, 12, 0, 1 + 0.2 * k),
    "pulse": lambda p, t, k: _around(p, 12, 12, 0, 1 - 0.18 * k),
    "slide": lambda p, t, k: p.translate(3.5 * math.sin(t * math.pi * 2), 0),
    "blink": lambda p, t, k: _around(p, 12, 12, 0, 1, 1 - 0.85 * k),
    "search": lambda p, t, k: (_around(p, 12, 12, 0, 1 - 0.1 * k), p.translate(1.8 * math.sin(t * math.pi * 4) * k, -1.4 * k)),
    "crawl": lambda p, t, k: p.translate(1.6 * math.sin(t * math.pi * 6) * k, -1.2 * k),
    "locate": lambda p, t, k: p.translate(0, -3.5 * k),
    "plug": lambda p, t, k: p.translate(0, -2.5 * k),
    "page": lambda p, t, k: _around(p, 12, 12, -6 * k, 1 - 0.08 * k),
    "stack": lambda p, t, k: p.translate(1.5 * k, -2 * k),
    "launch": lambda p, t, k: p.translate(2.4 * k, -2.4 * k),
    "adjust": lambda p, t, k: _around(p, 12, 12, 0, 1 - 0.1 * k),
}


def _overlay(painter, gesture, color, t, k):
    painter.setOpacity(painter.opacity() * k)
    accent = QColor(color)
    if gesture in {"scan", "reveal"}:
        y = 3 + 18 * t
        painter.drawLine(QPointF(2, y), QPointF(22, y))
    elif gesture in {"data", "filter", "type", "transfer"}:
        painter.setBrush(accent)
        for index in range(3):
            offset = (t + index / 3) % 1
            if gesture == "transfer":
                painter.drawEllipse(QPointF(4 + 16 * offset, 7 if index % 2 else 17), 1.4, 1.4)
            elif gesture == "type":
                painter.drawLine(QPointF(6 + 5 * index, 21), QPointF(8 + 5 * index, 21))
            else:
                painter.drawEllipse(QPointF(8 + 4 * index, 3 + 17 * offset), 1.1, 1.1)
    elif gesture in {"connect", "orbit"}:
        painter.setBrush(accent)
        for index in range(3):
            angle = 2 * math.pi * (t + index / 3)
            painter.drawEllipse(QPointF(12 + 10 * math.cos(angle), 12 + 10 * math.sin(angle)), 1.4, 1.4)
    elif gesture in {"flash", "check", "adjust", "pop"}:
        size = 1.5 + 3 * k
        painter.drawLine(QPointF(19 - size, 4), QPointF(19 + size, 4))
        painter.drawLine(QPointF(19, 4 - size), QPointF(19, 4 + size))
    elif gesture == "ring":
        painter.drawArc(QRectF(15, 1, 8, 8), 0, 90 * 16)
    elif gesture == "radar":
        accent.setAlphaF(0.22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.translate(12, 12)
        painter.rotate(360 * t)
        painter.drawPie(QRectF(-10, -10, 20, 20), 30 * 16, 50 * 16)


def paint_motion(painter, rect, name, color, progress):
    painter.save()
    painter.translate(rect.x(), rect.y())
    painter.scale(rect.width() / 24, rect.height() / 24)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    t = max(0.0, min(1.0, progress))
    if t <= 0 or t >= 1:
        _base(painter, name, color)
        painter.restore()
        return
    k = math.sin(math.pi * t) ** 2
    gesture = motion_for(name)
    painter.save()
    if gesture == "draw":
        _dashed(name, color, max(1, round(t * DRAW_STEPS))).render(painter, QRectF(0, 0, 24, 24))
    else:
        transform = TRANSFORMS.get(gesture)
        if transform is not None:
            transform(painter, t, k)
        _base(painter, name, color)
    painter.restore()
    _overlay(painter, gesture, color, t, k)
    painter.restore()
