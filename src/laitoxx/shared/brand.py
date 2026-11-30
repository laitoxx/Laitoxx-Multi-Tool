from __future__ import annotations

BRAND_ARTWORK = (
    '<circle cx="12" cy="12" r="10.5" stroke-width="1.1"/>'
    '<path d="M12 22 6.12 3.91 21.51 15.09H2.49L17.88 3.91Z" stroke-width="1.05"/>'
    '<path d="M9.95 11.2v2h.8M11.1 11.2h1.3m-.65 0v2M12.9 11.2l1.2 2m0-2-1.2 2" stroke-width=".55"/>'
)

SOCIAL_LINKS = (
    ("Website", "laitoxx.wtf", "https://laitoxx.wtf"),
    ("Telegram", "t.me/laitoxx", "https://t.me/laitoxx"),
    ("Chat", "t.me/laitoxx_chat", "https://t.me/laitoxx_chat"),
    ("GitHub", "github.com/laitoxx", "https://github.com/laitoxx"),
    ("Boosty", "boosty.to/laitoxxproject", "https://boosty.to/laitoxxproject"),
)


def brand_svg(color: str = "currentColor", size: int = 24) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-linecap="round" stroke-linejoin="round">{BRAND_ARTWORK}</svg>')
