from __future__ import annotations

import base64
import io

from PIL import Image

# I describe the front faces of the Java Edition skin layout as (x, y, width, height) boxes for both layers.
FRONT = {
    "head": ((8, 8, 8, 8), (40, 8, 8, 8)),
    "body": ((20, 20, 8, 12), (20, 36, 8, 12)),
    "right_arm": ((44, 20, 4, 12), (44, 36, 4, 12)),
    "left_arm": ((36, 52, 4, 12), (52, 52, 4, 12)),
    "right_leg": ((4, 20, 4, 12), (4, 36, 4, 12)),
    "left_leg": ((20, 52, 4, 12), (4, 52, 4, 12)),
}


def _png_uri(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _crop(skin: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    x, y, width, height = box
    return skin.crop((x, y, x + width, y + height))


def _load(data: bytes) -> Image.Image | None:
    try:
        image = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        return None
    if image.size not in ((64, 64), (64, 32)):
        return None
    if image.height == 32:
        # I upgrade legacy 64x32 skins by mirroring the right limbs, as the game itself does.
        upgraded = Image.new("RGBA", (64, 64))
        upgraded.paste(image, (0, 0))
        upgraded.paste(_crop(image, (44, 20, 4, 12)).transpose(Image.Transpose.FLIP_LEFT_RIGHT), (36, 52))
        upgraded.paste(_crop(image, (4, 20, 4, 12)).transpose(Image.Transpose.FLIP_LEFT_RIGHT), (20, 52))
        image = upgraded
        _clear_if_opaque(image, (32, 0, 32, 16))
    for _base_box, overlay in FRONT.values():
        _clear_if_filler(image, overlay)
    return image


def _clear(image: Image.Image, box: tuple[int, int, int, int]) -> None:
    x, y, width, height = box
    image.paste((0, 0, 0, 0), (x, y, x + width, y + height))


def _clear_if_opaque(image: Image.Image, box: tuple[int, int, int, int]) -> None:
    # I mirror the game rule for legacy skins: a hat layer without any transparent pixel is not drawn.
    if min(_crop(image, box).getchannel("A").getdata()) == 255:
        _clear(image, box)


def _clear_if_filler(image: Image.Image, box: tuple[int, int, int, int]) -> None:
    # I drop a fully opaque single-colour overlay because skin editors use it as filler, not as artwork.
    region = _crop(image, box)
    if min(region.getchannel("A").getdata()) == 255 and len(set(region.getdata())) == 1:
        _clear(image, box)


def render_head(data: bytes, scale: int = 16) -> str:
    skin = _load(data)
    if skin is None:
        return ""
    base, overlay = FRONT["head"]
    head = _crop(skin, base)
    head.alpha_composite(_crop(skin, overlay))
    return _png_uri(head.resize((8 * scale, 8 * scale), Image.Resampling.NEAREST))


def render_body(data: bytes, slim: bool = False, scale: int = 10) -> str:
    skin = _load(data)
    if skin is None:
        return ""
    canvas = Image.new("RGBA", (16, 32))
    arm = 3 if slim else 4
    places = {"head": (4, 0), "body": (4, 8), "right_arm": (4 - arm, 8), "left_arm": (12, 8), "right_leg": (4, 20), "left_leg": (8, 20)}
    for part, (base, overlay) in FRONT.items():
        width = arm if part.endswith("arm") else base[2]
        layer = _crop(skin, (base[0], base[1], width, base[3]))
        layer.alpha_composite(_crop(skin, (overlay[0], overlay[1], width, overlay[3])))
        canvas.alpha_composite(layer, places[part])
    return _png_uri(canvas.resize((16 * scale, 32 * scale), Image.Resampling.NEAREST))


def render_cape(data: bytes, scale: int = 10) -> str:
    try:
        cape = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        return ""
    unit = max(1, cape.width // 64)
    front = cape.crop((unit, unit, 11 * unit, 17 * unit))
    return _png_uri(front.resize((10 * scale, 16 * scale), Image.Resampling.NEAREST))
