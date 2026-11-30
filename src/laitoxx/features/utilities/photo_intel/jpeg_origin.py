from __future__ import annotations

import struct

_IJG_LUMA = (
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99,
)
_ZIGZAG = (
    0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21,
    28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61,
    54, 47, 55, 62, 63,
)
SOCIAL_SIDES = {
    "telegram": {1280, 2560},
    "whatsapp": {1600, 2048, 4096},
    "vk": {604, 807, 1080, 1280, 2560},
    "instagram": {1080, 1440},
    "facebook": {720, 960, 2048},
    "twitter": {680, 1200, 2048, 4096},
}
PHONE_SCREENS = {
    (1170, 2532), (1179, 2556), (1284, 2778), (1290, 2796), (1125, 2436), (1242, 2688), (828, 1792), (750, 1334),
    (1080, 2400), (1080, 2340), (1080, 2316), (1440, 3200), (1440, 3088), (1080, 1920), (1220, 2712), (1260, 2800),
}


def _ijg_table(quality: int) -> list[int]:
    scale = 5000 / quality if quality < 50 else 200 - quality * 2
    return [max(1, min(255, (value * scale + 50) // 100)) for value in _IJG_LUMA]


def estimate_quality(luma_natural_order: list[int]) -> dict:
    best = (10**9, 0)
    for quality in range(1, 101):
        reference = _ijg_table(quality)
        error = sum(abs(a - b) for a, b in zip(reference, luma_natural_order, strict=True))
        best = min(best, (error, quality))
    error, quality = best
    return {"quality": quality, "ijg_exact": error == 0, "ijg_error": error}


def parse_jpeg(data: bytes) -> dict:
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("Not a JPEG file")
    info: dict = {"segments": [], "tables": {}, "progressive": False, "subsampling": "", "app": [], "comment": ""}
    index = 2
    while index < len(data) - 4:
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            index += 2
            continue
        if marker == 0xD9:
            break
        length = struct.unpack(">H", data[index + 2 : index + 4])[0]
        body = data[index + 4 : index + 2 + length]
        info["segments"].append(marker)
        if 0xE0 <= marker <= 0xEF:
            identifier = body[:14].split(b"\x00", 1)[0].decode("latin-1", "replace")
            info["app"].append(f"APP{marker - 0xE0}:{identifier}")
        elif marker == 0xDB:
            position = 0
            while position < len(body):
                precision, table_id = body[position] >> 4, body[position] & 15
                size = 128 if precision else 64
                raw = body[position + 1 : position + 1 + size]
                values = list(struct.unpack(">64H", raw)) if precision else list(raw)
                natural = [0] * 64
                for order, value in enumerate(values[:64]):
                    natural[_ZIGZAG[order]] = value
                info["tables"][table_id] = natural
                position += 1 + size
        elif marker in (0xC0, 0xC1, 0xC2):
            info["progressive"] = marker == 0xC2
            info["height"], info["width"] = struct.unpack(">HH", body[1:5])
            components = body[5]
            factors = [(body[6 + 3 * n + 1] >> 4, body[6 + 3 * n + 1] & 15) for n in range(components)]
            if components == 3:
                h0, v0 = factors[0]
                info["subsampling"] = {(1, 1): "4:4:4", (2, 1): "4:2:2", (2, 2): "4:2:0", (1, 2): "4:4:0"}.get((h0, v0), f"{h0}x{v0}")
            else:
                info["subsampling"] = "gray"
        elif marker == 0xFE:
            info["comment"] = body[:200].decode("utf-8", "replace")
        elif marker == 0xDA:
            break
        index += 2 + length
    return info


def fingerprint(data: bytes, exif: dict | None = None) -> dict:
    info = parse_jpeg(data)
    exif = exif or {}
    luma = info["tables"].get(0)
    quality = estimate_quality(luma) if luma else {"quality": None, "ijg_exact": False, "ijg_error": None}
    width, height = info.get("width", 0), info.get("height", 0)
    long_side = max(width, height)
    apps = info["app"]
    has_exif = any(item.startswith("APP1:Exif") for item in apps)
    has_xmp = any("http://ns.adobe.com" in item or item.startswith("APP1:http") for item in apps)
    has_icc = any(item.startswith("APP2:ICC") for item in apps)
    has_mpf = any(item.startswith("APP2:MPF") for item in apps)
    photoshop = any(item.startswith("APP13:Photoshop") for item in apps) or any(item.startswith("APP14:Adobe") for item in apps)
    make = str(exif.get("Make", "")).strip()
    software = str(exif.get("Software", "")).strip()
    signals = [
        f"{width}×{height}, " + ("progressive" if info["progressive"] else "baseline") + f", {info['subsampling']}",
        "Quality ≈ {q} ({kind})".format(
            q=quality["quality"], kind="IJG/libjpeg table" if quality["ijg_exact"] else f"custom table, deviation {quality['ijg_error']}"
        ) if quality["quality"] else "No luminance table",
        "Segments: " + (", ".join(dict.fromkeys(apps)) or "none"),
    ]
    scores: dict[str, tuple[int, list[str]]] = {}

    def score(name: str, points: int, reason: str) -> None:
        total, reasons = scores.get(name, (0, []))
        scores[name] = (total + points, reasons + [reason])

    stripped = not has_exif and not has_xmp
    q = quality["quality"] or 0
    if make.lower() == "apple":
        score("iphone_original", 3, f"EXIF Make: {make}")
        if has_mpf:
            score("iphone_original", 1, "MPF segment")
        if not quality["ijg_exact"]:
            score("iphone_original", 2, "non-IJG quantization table typical for Apple encoder")
        if has_icc:
            score("iphone_original", 1, "embedded ICC profile")
    if make and make.lower() != "apple":
        score("camera_or_android_original", 3, f"EXIF Make: {make}")
        if exif.get("Model"):
            score("camera_or_android_original", 1, f"Model: {exif.get('Model')}")
    editor = any(name in software.lower() for name in ("photoshop", "lightroom", "gimp", "affinity", "snapseed", "picsart"))
    if editor:
        score("edited", 4, f"Software: {software}")
    if photoshop:
        score("edited", 3, "Adobe/Photoshop segment (APP13/APP14)")
    if stripped:
        for name, sides in SOCIAL_SIDES.items():
            if long_side in sides:
                score(name, 2, f"long side {long_side}px matches typical {name} size")
        if quality["ijg_exact"]:
            if 85 <= q <= 92:
                score("telegram", 2, f"IJG quality {q} without metadata")
                score("vk", 1, f"IJG quality {q} without metadata")
            if 70 <= q <= 82:
                score("whatsapp", 2, f"IJG quality {q} without metadata")
                score("facebook", 1, f"IJG quality {q} without metadata")
            if 75 <= q <= 85 and long_side in SOCIAL_SIDES["instagram"]:
                score("instagram", 1, f"IJG quality {q}")
        score("messenger_or_social", 1, "all metadata stripped")
    if (min(width, height), max(width, height)) in PHONE_SCREENS:
        score("screenshot", 3, f"{width}×{height} matches a phone screen resolution")
        if stripped:
            score("screenshot", 1, "no camera metadata")
    if info["comment"]:
        signals.append(f"Comment: {info['comment'][:120]}")
    ranked = sorted(
        ({"source": name, "score": total, "reasons": reasons} for name, (total, reasons) in scores.items()),
        key=lambda item: -item["score"],
    )
    return {"info": {k: v for k, v in info.items() if k != "tables"}, "quality": quality, "signals": signals,
            "hypotheses": ranked[:5], "stripped": stripped}
