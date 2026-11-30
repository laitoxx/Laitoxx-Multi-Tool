import json
import re
from functools import lru_cache

from PyQt6.QtCore import QByteArray, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QIconEngine, QPainter, QPixmap, QPixmapCache
from PyQt6.QtSvg import QSvgRenderer

from laitoxx.shared.brand import BRAND_ARTWORK

# I keep the Laitoxx mark as original artwork; every other glyph comes from the ISC-licensed Lucide set.
BRAND = {"brand": BRAND_ARTWORK}


def _load_icons() -> dict[str, str]:
    from laitoxx.core.settings.paths import ICONS_DIR

    try:
        data = json.loads((ICONS_DIR / "lucide.json").read_text(encoding="utf-8"))
        return dict(data.get("icons", {}))
    except (OSError, ValueError):
        return {}


PATHS = {**_load_icons(), **BRAND}
PATHS.setdefault("info", '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>')
PATHS.setdefault("code", PATHS["info"])

PREFIX_ICONS = {
    "\u2699": "settings",
    "\U0001f50c": "plugin",
    "⧉": "external",
    "⌫": "trash",
    "\u2715": "close",
    "\u2716": "close",
    "\u274c": "close",
    "\u2713": "check",
    "\u2705": "check",
    "\u26a0": "warning",
    "\U0001f6a8": "warning",
    "\u2605": "star-filled",
    "\u2606": "star",
    "\u270f": "edit",
    "\u270e": "edit",
    "\U0001f4cb": "clipboard",
    "\U0001f50e": "search",
    "\U0001f50d": "search",
    "⌕": "search",
    "◎": "user",
    "◇": "shield",
    "\U0001f3a8": "palette",
    "\U0001f501": "refresh",
    "\u2726": "graph",
    "▶": "play",
    "⏹": "stop",
    "⟳": "refresh",
    "↗": "external",
    "⤢": "external",
    "⊕": "plus",
    "⊖": "minus",
    "\U0001f4c2": "folder",
    "\U0001f4be": "save",
    "\U0001f30d": "globe",
    "\U0001f552": "clock",
    "\u26c5": "cloud",
    "\U0001f4de": "phone",
    "\u2714": "check",
    "\u2630": "database",
    "\u272a": "shield",
    "\u26d3": "graph",
    "\U0001f550": "clock",
    "\U0001f4b5": "wallet",
    "⎘": "copy",
    "⇄": "transfer",
    "◉": "graph",
    "›": "chevron",
    "⌄": "chevron-down",
}

CATEGORY_ICONS = {
    "social": "user",
    "development": "code",
    "gaming": "gaming",
    "dating": "heart",
    "professional": "briefcase",
    "music": "music",
    "video": "image",
    "forums": "message",
    "blogging": "edit",
    "crypto": "wallet",
    "shopping": "wallet",
    "adult": "shield",
    "media": "image",
    "art": "palette",
    "education": "code",
    "finance": "wallet",
    "government": "briefcase",
    "messaging": "message",
    "other": "globe",
}


def svg_markup(name: str, color: str = "currentColor") -> str:
    # I resolve filled details too, since Qt SVG paints an unresolved currentColor fill black.
    artwork = PATHS.get(name, PATHS["info"]).replace("currentColor", color)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round">{artwork}</svg>'
    )


def icon_color(value: str) -> QColor:
    color = QColor(value)
    if not color.isValid() and value.startswith("rgb"):
        components = re.findall(r"[\d.]+", value)
        if len(components) >= 3:
            color = QColor(*(min(255, int(float(c))) for c in components[:3]))
    return color if color.isValid() else QColor("#b7afce")


def split_icon_text(text: str) -> tuple[str | None, str]:
    stripped = text.lstrip()
    name = PREFIX_ICONS.get(stripped[:1])
    return (name, stripped[1:].lstrip("\ufe0f ")) if name else (None, text)


class SvgIconEngine(QIconEngine):
    def __init__(self, name: str, color: str):
        super().__init__()
        self.name, self.color = name, icon_color(color).name()
        artwork = PATHS.get(name, PATHS["code"]).replace("currentColor", self.color)
        self.renderer = QSvgRenderer(
            QByteArray(
                (
                    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
                    f'stroke="{self.color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
                    f"{artwork}</svg>"
                ).encode()
            )
        )

    def clone(self):
        return SvgIconEngine(self.name, self.color)

    def paint(self, painter, rect, mode, state):
        painter.save()
        if mode == QIcon.Mode.Disabled:
            painter.setOpacity(0.38)
        self.renderer.render(painter, QRectF(rect))
        painter.restore()

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size, mode, state, scale):
        key = f"laitoxx:{self.name}:{self.color}:{size.width()}:{size.height()}:{scale}:{mode.value}"
        cached = QPixmapCache.find(key)
        if cached is not None:
            return cached
        pixmap = QPixmap(size * scale)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        self.paint(painter, pixmap.rect(), mode, state)
        painter.end()
        pixmap.setDevicePixelRatio(scale)
        QPixmapCache.insert(key, pixmap)
        return pixmap


@lru_cache(maxsize=128)
def _icon(name: str, color: str) -> QIcon:
    return QIcon(SvgIconEngine(name, color))


def icon(name: str, color: str = "#b7afce") -> QIcon:
    return QIcon(_icon(name, color))


def set_icon(widget, name: str, color: str = "#b7afce") -> None:
    widget.setProperty("iconName", name)
    widget.setProperty("iconColor", icon_color(color).name())
    widget.setIcon(icon(name, color))
    if hasattr(widget, "setIconSize"):
        widget.setIconSize(QSize(18, 18))
