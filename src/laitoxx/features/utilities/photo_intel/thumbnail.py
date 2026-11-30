from __future__ import annotations

import io
import struct

import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat


def _tiff_values(raw: bytes):
    order = raw[:2]
    if order not in (b"II", b"MM"):
        return None
    endian = "<" if order == b"II" else ">"
    return endian, struct.unpack(endian + "I", raw[4:8])[0]


def extract_thumbnail(exif_bytes: bytes) -> bytes | None:
    if not exif_bytes:
        return None
    raw = exif_bytes[6:] if exif_bytes.startswith(b"Exif\x00\x00") else exif_bytes
    header = _tiff_values(raw)
    if header is None:
        return None
    endian, offset = header
    try:
        count = struct.unpack(endian + "H", raw[offset : offset + 2])[0]
        next_ifd = struct.unpack(endian + "I", raw[offset + 2 + count * 12 : offset + 6 + count * 12])[0]
        if not next_ifd:
            return None
        count = struct.unpack(endian + "H", raw[next_ifd : next_ifd + 2])[0]
        start = length = None
        for entry in range(count):
            base = next_ifd + 2 + entry * 12
            tag, _type, _count, value = struct.unpack(endian + "HHII", raw[base : base + 12])
            if tag == 0x0201:
                start = value
            elif tag == 0x0202:
                length = value
        if start is None or not length:
            return None
        data = raw[start : start + length]
        return data if data.startswith(b"\xff\xd8") else None
    except struct.error:
        return None


def block_difference(first: Image.Image, second: Image.Image) -> float:
    a = np.asarray(first.convert("L").filter(ImageFilter.GaussianBlur(1.5)), dtype=float)
    b = np.asarray(second.convert("L").filter(ImageFilter.GaussianBlur(1.5)), dtype=float)
    a = (a - a.mean()) / (a.std() + 1e-6)
    b = (b - b.mean()) / (b.std() + 1e-6)
    difference = np.abs(a - b)
    height, width = difference.shape
    bh, bw = max(1, height // 8), max(1, width // 8)
    blocks = [difference[y:y + bh, x:x + bw].mean() for y in range(0, height - bh + 1, bh) for x in range(0, width - bw + 1, bw)]
    return float(max(blocks)) if blocks else 0.0


def compare(main: Image.Image, thumbnail_bytes: bytes) -> dict:
    thumb = Image.open(io.BytesIO(thumbnail_bytes))
    thumb.load()
    thumb = thumb.convert("RGB")
    main_rgb = main.convert("RGB")
    main_ratio = main_rgb.width / main_rgb.height
    thumb_ratio = thumb.width / thumb.height
    ratio_delta = abs(main_ratio - thumb_ratio) / thumb_ratio
    rotated = abs(main_ratio - 1 / thumb_ratio) / (1 / thumb_ratio) < 0.02 and ratio_delta > 0.05
    if rotated:
        main_rgb = main_rgb.transpose(Image.Transpose.ROTATE_90)
    fitted = ImageOps.fit(main_rgb, thumb.size, Image.Resampling.LANCZOS) if ratio_delta > 0.02 and not rotated else main_rgb.resize(thumb.size, Image.Resampling.LANCZOS)
    difference = ImageChops.difference(fitted.convert("L"), thumb.convert("L"))
    stats = ImageStat.Stat(difference)
    mean = stats.mean[0]
    bins = difference.histogram()
    changed = sum(bins[32:]) / max(1, sum(bins))
    heat = difference.point(lambda value: min(255, value * 4)).convert("L")
    findings = []
    if ratio_delta > 0.02 and not rotated:
        findings.append("aspect_changed")
    block = block_difference(fitted, thumb)
    if block > 0.35:
        findings.append("content_changed")
    return {
        "thumbnail": thumb,
        "fitted": fitted,
        "difference": ImageOps.colorize(heat, black="#000000", white="#ff3355"),
        "main_ratio": round(main_ratio, 4),
        "thumb_ratio": round(thumb_ratio, 4),
        "ratio_delta": round(ratio_delta, 4),
        "rotated": rotated,
        "mean_difference": round(mean, 2),
        "changed_share": round(changed, 4),
        "block_difference": round(block, 3),
        "findings": findings,
    }
