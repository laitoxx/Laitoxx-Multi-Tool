from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from laitoxx.features.utilities.photo_intel.authenticity import classify_image  # noqa: E402
from laitoxx.features.utilities.photo_intel.auto_screen import (  # noqa: E402
    OCR_LANGUAGES,
    file_name_time,
    screen_findings,
)
from laitoxx.features.utilities.photo_intel.exif_info import photo_context  # noqa: E402
from laitoxx.features.utilities.photo_intel.ocr import ensure_languages  # noqa: E402
from laitoxx.features.utilities.photo_intel.screenshot import (  # noqa: E402
    detect,
    guess_carrier,
    parse_statusbar,
    read_statusbar,
)
from laitoxx.features.utilities.photo_intel.stars import detect_stars  # noqa: E402
from laitoxx.features.utilities.photo_intel.statusbar import infer  # noqa: E402

SAMPLES = ROOT / "cache" / "photo_samples"


def star_field(stars: int, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    pixels = rng.normal(14, 3, (900, 1400, 3))
    for _ in range(stars):
        y, x = rng.integers(2, 898), rng.integers(2, 1398)
        pixels[y - 1:y + 2, x - 1:x + 2] += rng.uniform(40, 200)
    pixels[700:, :] = rng.normal(6, 2, (200, 1400, 3))
    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGB")


def phone_screen(text_left: str, text_right: str) -> Image.Image:
    image = Image.new("RGB", (1080, 2340), (250, 250, 250))
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=44)
    draw.text((60, 30), text_left, fill=(10, 10, 10), font=font)
    draw.text((780, 30), text_right, fill=(10, 10, 10), font=font)
    draw.rectangle([0, 200, 1080, 360], fill=(30, 120, 220))
    draw.text((60, 250), "Messages", fill=(255, 255, 255), font=font)
    return image


def offline_checks() -> None:
    parsed = parse_statusbar("MTC 4G 14:32 87%")
    assert parsed["clock"] == "14:32" and parsed["battery"] == 87 and parsed["network"] == "4G" and parsed["carrier"] == "МТС", parsed
    parsed = parse_statusbar("-98 T-Mobile 10: 13 4 % 70%")
    assert parsed["clock"] == "10:13" and parsed["battery"] == 70 and parsed["carrier"] == "T-Mobile", parsed
    assert parse_statusbar("22:34 So., 26. Apr.")["date"] == "So. 26. Apr."
    assert parse_statusbar("blau 14:35 100 %")["carrier"] == "blau"
    assert guess_carrier("ssl 中華電信人で") == "中華電信"
    assert infer("中華電信", "下午7:27")["ranked"][0]["country"] == "TW"
    print("PASS statusbar_parsing")

    assert file_name_time("Screenshot_20231012-143201.png").strftime("%Y-%m-%d %H:%M") == "2023-10-12 14:32"
    assert file_name_time("Screenshot 2024-02-01 at 09.05.11.png").strftime("%H:%M") == "09:05"
    from datetime import datetime

    keys = {item["key"] for item in screen_findings({"reasons": []}, {"clock": "14:32", "twelve_hour": False}, datetime(2024, 1, 1, 14, 33))}
    assert "af_status_clock_match" in keys, keys
    keys = {item["key"] for item in screen_findings({"reasons": []}, {"clock": "9:41", "twelve_hour": False}, datetime(2024, 1, 1, 15, 0))}
    assert "af_status_clock_mismatch" in keys, keys
    print("PASS screen_time_correlation")

    screen = phone_screen("14:32", "87%")
    verdict = detect(screen, path="image.png", exif={}, fmt="PNG")
    assert verdict["is_screenshot"] and verdict["has_statusbar_band"], verdict
    photo = star_field(0, 3)
    assert not detect(photo, path="image.jpg", exif={"Make": "Canon", "Model": "EOS"}, fmt="JPEG")["is_screenshot"]
    print("PASS screenshot_detection")

    languages = ensure_languages(("eng",), download=False)
    if languages:
        statusbar = read_statusbar(screen, languages)
        assert statusbar and statusbar["clock"] == "14:32" and statusbar["battery"] == 87, statusbar
        print("PASS statusbar_ocr")
    else:
        print("SKIP statusbar_ocr: no Tesseract language data")

    assert detect_stars(star_field(900, 1))["has_stars"]
    assert not detect_stars(star_field(10, 2))["has_stars"]
    assert not detect_stars(phone_screen("9:41", "100%"))["has_stars"]
    print("PASS star_detection")

    blank = classify_image(Image.new("RGB", (64, 64), (120, 120, 120)))
    assert blank["verdict"] == "insufficient", blank
    print("PASS model_insufficient")


def sample_checks(entries: list[dict]) -> None:
    categories = [entry for entry in entries if entry["source"] == "wikimedia_commons_category" and (SAMPLES / entry["file"]).exists()]
    photos = [entry for entry in entries if entry["source"] == "wikimedia_commons" and (SAMPLES / entry["file"]).exists()]
    screens = [entry for entry in categories if entry["truth"]["kind"] == "screenshot"]
    caught = clocks = 0
    languages = ensure_languages(OCR_LANGUAGES, download=False)
    for entry in screens:
        path = str(SAMPLES / entry["file"])
        context = photo_context(path)
        with Image.open(path) as image:
            picture = image.convert("RGB")
        caught += detect(picture, path=path, exif=context.get("exif"), fmt=context.get("format", ""))["is_screenshot"]
        if languages:
            statusbar = read_statusbar(picture, languages)
            clocks += bool(statusbar and statusbar["clock"])
    false_screens = 0
    for entry in photos + [entry for entry in categories if entry["truth"]["kind"] != "screenshot"]:
        path = str(SAMPLES / entry["file"])
        context = photo_context(path)
        with Image.open(path) as image:
            false_screens += detect(image.convert("RGB"), path=path, exif=context.get("exif"), fmt=context.get("format", ""))["is_screenshot"]
    assert caught >= len(screens) * 0.9 and false_screens == 0, (caught, len(screens), false_screens)
    print(f"PASS sample_screenshots caught={caught}/{len(screens)} false={false_screens} clocks_read={clocks}")

    truth_stars = [entry for entry in categories if entry["truth"]["kind"] == "stars"]
    found = sum(detect_stars(Image.open(SAMPLES / entry["file"]))["has_stars"] for entry in truth_stars)
    false_stars = sum(detect_stars(Image.open(SAMPLES / entry["file"]))["has_stars"] for entry in photos)
    assert found >= len(truth_stars) * 0.75 and false_stars <= 1, (found, len(truth_stars), false_stars)
    print(f"PASS sample_stars found={found}/{len(truth_stars)} false_on_photos={false_stars}")

    real = sum(classify_image(Image.open(SAMPLES / entry["file"]))["verdict"] == "photo" for entry in photos)
    assert real >= len(photos) * 0.65, (real, len(photos))
    print(f"PASS sample_model photo={real}/{len(photos)}")


def main() -> int:
    warnings.filterwarnings("ignore")
    offline_checks()
    manifest = SAMPLES / "manifest.json"
    entries = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else []
    if any(entry["source"] == "wikimedia_commons_category" for entry in entries):
        sample_checks(entries)
    else:
        print("SKIP samples: run scripts/fetch_photo_samples.py")
    print("photo screen runtime audit passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
