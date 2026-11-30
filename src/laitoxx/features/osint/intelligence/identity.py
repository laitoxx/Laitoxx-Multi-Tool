from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, ImageStat

from .identity_rules import correlate_many, correlate_profiles  # noqa: F401


def _bits_to_hex(bits) -> str:
    bits = list(bits)
    return f"{int(''.join('1' if bit else '0' for bit in bits), 2):0{len(bits) // 4}x}"


def _dhash(image: Image.Image, size: int = 8) -> str:
    gray = ImageOps.grayscale(image).resize((size + 1, size), Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    return _bits_to_hex(
        pixels[row * (size + 1) + col] > pixels[row * (size + 1) + col + 1]
        for row in range(size)
        for col in range(size)
    )


def _ahash(image: Image.Image, size: int = 8) -> str:
    gray = ImageOps.grayscale(image).resize((size, size), Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    mean = sum(pixels) / len(pixels)
    return _bits_to_hex(pixel >= mean for pixel in pixels)


def _distance(left: str, right: str) -> int:
    return (int(left, 16) ^ int(right, 16)).bit_count()


def avatar_fingerprint(path: str) -> dict[str, Any]:
    if Path(path).stat().st_size > 5_000_000:
        raise ValueError("Avatar exceeds the fingerprint byte budget")
    raw = Path(path).read_bytes()
    with Image.open(path) as source:
        if source.width * source.height > 16_000_000:
            raise ValueError("Avatar exceeds the fingerprint pixel budget")
        image = ImageOps.exif_transpose(source).convert("RGB")
        stat = ImageStat.Stat(image.resize((1, 1)))
        return {
            "file": str(path),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "width": image.width,
            "height": image.height,
            "aspect_ratio": round(image.width / image.height, 4),
            "dhash": _dhash(image),
            "ahash": _ahash(image),
            "mean_rgb": [round(value, 2) for value in stat.mean],
            "flipped_dhash": _dhash(ImageOps.mirror(image)),
            "center_crop_dhash": _dhash(ImageOps.fit(image, (256, 256))),
        }


def compare_avatars(first_path: str, second_path: str) -> dict[str, Any]:
    first = avatar_fingerprint(first_path)
    second = avatar_fingerprint(second_path)
    direct = _distance(first["dhash"], second["dhash"])
    flipped = _distance(first["dhash"], second["flipped_dhash"])
    cropped = _distance(first["center_crop_dhash"], second["center_crop_dhash"])
    best = min(direct, flipped, cropped)
    similarity = round((1 - best / 64) * 100, 1)
    variant = ["direct", "mirrored", "center-cropped"][[direct, flipped, cropped].index(best)]
    return {
        "similarity": similarity,
        "best_variant": variant,
        "hamming_distance": best,
        "exact_file": first["sha256"] == second["sha256"],
        "first": first,
        "second": second,
    }


@dataclass(frozen=True)
class AccountProfile:
    username: str
    platform: str = ""
    display_name: str = ""
    bio: str = ""
    avatar_hash: str = ""
    links: tuple[str, ...] = ()
    profile_url: str = ""
    account_id: str = ""
    provenance: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, data: dict):
        return cls(
            username=str(data.get("username", "")),
            platform=str(data.get("platform", "")),
            display_name=str(data.get("display_name", "")),
            bio=str(data.get("bio", "")),
            avatar_hash=str(data.get("avatar_hash", "")),
            links=tuple(data.get("links", []) or []),
            profile_url=str(data.get("profile_url") or ""),
            account_id=str(data.get("account_id") or ""),
            provenance=tuple(data.get("provenance") or []),
        )


def avatar_fingerprint_tool(value: str | None = None):
    value = value if value is not None else input("path1 | path2: ")
    paths = [part.strip() for part in value.split("|", 1)]
    result = compare_avatars(*paths) if len(paths) == 2 else avatar_fingerprint(paths[0])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def username_correlation_tool(value: str | None = None):
    value = value if value is not None else input()
    try:
        raw = json.loads(value)
        profiles = [AccountProfile.from_mapping(item) for item in raw]
    except (json.JSONDecodeError, TypeError):
        profiles = [AccountProfile(username=item.strip()) for item in value.splitlines() if item.strip()]
    result = correlate_many(profiles)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result
