from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor

from .models import Cape, Identity, MinecraftReport
from .skin_render import render_body, render_cape, render_head
from .transport import Transport

PNG = b"\x89PNG\r\n\x1a\n"


def _image_cape(transport: Transport, provider: str, url: str) -> Cape:
    fetch = transport.get(url, timeout=8, limit=300_000)
    if fetch.ok and fetch.content.startswith(PNG):
        return Cape(provider, True, render_cape(fetch.content), url)
    return Cape(provider, False, url=url, detail=fetch.state())


def _minecraftcapes(transport: Transport, identity: Identity) -> Cape:
    url = f"https://api.minecraftcapes.net/profile/{identity.raw_uuid}"
    fetch = transport.get(url, timeout=8)
    data = fetch.json() if fetch.ok else None
    encoded = ((data or {}).get("textures") or {}).get("cape") if isinstance(data, dict) else None
    if not encoded:
        return Cape("MinecraftCapes", False, url=url, detail=fetch.state())
    try:
        image = base64.b64decode(encoded)
    except ValueError:
        return Cape("MinecraftCapes", False, url=url, detail="invalid texture")
    return Cape("MinecraftCapes", True, render_cape(image), url, "animated" if (data or {}).get("animatedCape") else "")


def scan_cosmetics(transport: Transport, report: MinecraftReport, identity: Identity, skin: bytes) -> None:
    if skin:
        report.renders["head"] = render_head(skin)
        report.renders["body"] = render_body(skin, identity.slim)
    jobs = [lambda: _image_cape(transport, "OptiFine", f"http://s.optifine.net/capes/{identity.username}.png")]
    if identity.cape_url:
        jobs.append(lambda: _image_cape(transport, "Mojang", identity.cape_url))
    if identity.uuid:
        jobs.append(lambda: _image_cape(transport, "LabyMod", f"https://dl.labymod.net/capes/{identity.uuid}"))
        jobs.append(lambda: _minecraftcapes(transport, identity))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for cape in pool.map(lambda job: job(), jobs):
            report.capes.append(cape)
            report.status(f"{cape.provider} cape", "ok" if cape.active or cape.detail in ("not_found", "ok") else cape.detail,
                          "cape found" if cape.active else "")
