from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
import warnings
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from laitoxx.features.utilities.photo_intel.auto import run_auto  # noqa: E402
from laitoxx.features.utilities.photo_intel.auto_checks import in_view, resolve_time, view_cone  # noqa: E402
from laitoxx.features.utilities.photo_intel.environment import offset_hours  # noqa: E402
from laitoxx.features.utilities.photo_intel.exif_info import photo_context  # noqa: E402
from laitoxx.features.utilities.photo_intel.scene import describe_scene  # noqa: E402

SAMPLES = ROOT / "cache" / "photo_samples"


def keys(report: dict) -> set[str]:
    return {item["key"] for item in report["findings"]}


def synthetic_scene(night: bool) -> Image.Image:
    height, width = 600, 900
    rows = np.linspace(0, 1, height)[:, None, None]
    if night:
        sky = np.array([8, 10, 25]) * (1 - rows) + np.array([20, 20, 30]) * rows
    else:
        sky = np.array([90, 150, 235]) * (1 - rows) + np.array([110, 120, 100]) * rows
    pixels = np.repeat(sky, width, axis=1)
    pixels += np.random.default_rng(1).normal(0, 4, pixels.shape)
    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGB")


def gps_exif(latitude: float, longitude: float, local: str, offset: str | None, gps_stamp: tuple | None) -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "Canon"
    exif[0x0110] = "Canon EOS 5D Mark IV"
    exif[0x0132] = local
    details = exif.get_ifd(0x8769)
    details[0x9003] = local
    if offset:
        details[0x9011] = offset
    gps = exif.get_ifd(0x8825)
    gps[1] = "N" if latitude >= 0 else "S"
    gps[2] = tuple(float(part) for part in _dms(abs(latitude)))
    gps[3] = "E" if longitude >= 0 else "W"
    gps[4] = tuple(float(part) for part in _dms(abs(longitude)))
    if gps_stamp:
        gps[29] = gps_stamp[0]
        gps[7] = tuple(float(part) for part in gps_stamp[1])
    return exif.tobytes()


def _dms(value: float) -> tuple[float, float, float]:
    degrees = int(value)
    minutes = int((value - degrees) * 60)
    seconds = round(((value - degrees) * 60 - minutes) * 60, 4)
    return degrees, minutes, seconds


def offline_checks(folder: Path) -> None:
    day = synthetic_scene(False)
    path = folder / "paris_offset.jpg"
    day.save(path, quality=92, exif=gps_exif(48.8584, 2.2945, "2023:07:14 14:00:00", "+02:00", ("2023:07:14", (12, 0, 0))))
    context = photo_context(str(path))
    assert context["gps"] and abs(context["gps"]["latitude"] - 48.8584) < 1e-3, context["gps"]
    utc, source, findings, offset = resolve_time(context)
    assert source == "exif_offset" and offset == 2 and utc.hour == 12, (source, offset, utc)
    assert any(item["key"] == "af_time_match" for item in findings)
    print("PASS exif_offset_and_gps_time")

    path = folder / "tokyo_no_offset.jpg"
    day.save(path, quality=92, exif=gps_exif(35.6586, 139.7454, "2023:01:10 18:30:00", None, ("2023:01:10", (9, 30, 0))))
    utc, source, findings, offset = resolve_time(photo_context(str(path)))
    assert source == "gps" and offset == 9 and utc.hour == 9, (source, offset, utc)
    print("PASS offset_derived_from_gps")

    path = folder / "drift.jpg"
    day.save(path, quality=92, exif=gps_exif(35.6586, 139.7454, "2023:01:10 18:47:00", None, ("2023:01:10", (9, 30, 0))))
    _utc, _source, findings, _offset = resolve_time(photo_context(str(path)))
    assert any(item["key"] == "af_clock_drift" for item in findings), findings
    print("PASS clock_drift")

    assert offset_hours("Europe/Paris", datetime(2023, 2, 1, 12)) == 1
    assert offset_hours("Europe/Paris", datetime(2023, 7, 1, 12)) == 2
    assert offset_hours("Europe/Moscow", datetime(2014, 7, 1, 12)) == 4
    print("PASS zone_offsets")

    night_scene, day_scene = describe_scene(synthetic_scene(True)), describe_scene(day)
    assert night_scene["looks_night"] and not night_scene["looks_daylight"], night_scene
    assert day_scene["looks_daylight"] and not day_scene["looks_night"], day_scene
    print("PASS scene_day_night")

    cone = view_cone(40.7484, -73.9857, 90, 60, 500)
    assert len(cone) == 11 and cone[0] == cone[-1]
    items = [{"title": "east", "latitude": 40.7484, "longitude": -73.98, "distance": 480},
             {"title": "west", "latitude": 40.7484, "longitude": -73.99, "distance": 340}]
    assert [item["title"] for item in in_view(items, 40.7484, -73.9857, 90, 60, 3000)] == ["east"]
    print("PASS view_cone")

    report = run_auto(str(folder / "paris_offset.jpg"), network=False)
    assert "af_time_match" in keys(report) and report["facts"]["utc_source"] == "exif_offset", report["findings"]
    stripped = folder / "stripped.jpg"
    Image.open(folder / "paris_offset.jpg").save(stripped, quality=85)
    report = run_auto(str(stripped), network=False)
    assert {"af_no_gps", "af_no_time"} <= keys(report), report["findings"]
    print("PASS auto_offline")


def manifest() -> list[dict]:
    path = SAMPLES / "manifest.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def sample_checks(entries: list[dict], folder: Path, network: bool) -> None:
    commons = [entry for entry in entries if entry["source"] == "wikimedia_commons" and (SAMPLES / entry["file"]).exists()]
    matched = 0
    for entry in commons:
        gps = photo_context(str(SAMPLES / entry["file"])).get("gps") or {}
        truth = entry["truth"]
        if truth["latitude"] is None or not gps:
            continue
        assert abs(gps["latitude"] - truth["latitude"]) < 1e-3 and abs(gps["longitude"] - truth["longitude"]) < 1e-3, entry["file"]
        matched += 1
    print(f"PASS commons_gps {matched}/{len(commons)}")

    directions = []
    for entry in commons:
        expected = entry["truth"]["direction_from_title"]
        actual = (photo_context(str(SAMPLES / entry["file"])).get("gps") or {}).get("direction")
        if expected is not None and actual is not None:
            directions.append(abs((actual - expected + 180) % 360 - 180))
    if directions:
        close = sum(value <= 10 for value in directions)
        assert close >= len(directions) * 0.7, directions
        print(f"PASS title_directions {close}/{len(directions)}")

    thumbs = {"match": 0, "flagged": 0}
    derived = {"cropped": 0, "edited": 0, "stripped": 0, "total": 0}
    for entry in commons:
        source = SAMPLES / entry["file"]
        report = run_auto(str(source), network=False)
        if "af_thumb_match" in keys(report):
            thumbs["match"] += 1
        elif keys(report) & {"af_thumb_cropped", "af_thumb_edited"}:
            thumbs["flagged"] += 1
        if "af_thumb_match" not in keys(report):
            continue
        with Image.open(source) as image:
            image.load()
            exif = image.info.get("exif", b"")
            picture = image.convert("RGB")
        width, height = picture.size
        derived["total"] += 1
        cropped = folder / "cropped.jpg"
        picture.crop((0, 0, int(width * 0.7), height)).save(cropped, quality=92, exif=exif)
        derived["cropped"] += "af_thumb_cropped" in keys(run_auto(str(cropped), network=False))
        edited = folder / "edited.jpg"
        patched = picture.copy()
        ImageDraw.Draw(patched).rectangle([width * 0.35, height * 0.35, width * 0.65, height * 0.65], fill=(128, 128, 128))
        patched.save(edited, quality=92, exif=exif)
        derived["edited"] += "af_thumb_edited" in keys(run_auto(str(edited), network=False))
        telegram = folder / "telegram.jpg"
        small = picture.copy()
        small.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        small.save(buffer, "JPEG", quality=87)
        telegram.write_bytes(buffer.getvalue())
        derived["stripped"] += "af_no_gps" in keys(run_auto(str(telegram), network=False))
    assert thumbs["flagged"] <= max(2, thumbs["match"] // 4), thumbs
    assert derived["total"] and derived["cropped"] == derived["total"], derived
    assert derived["edited"] >= derived["total"] * 0.9, derived
    assert derived["stripped"] == derived["total"], derived
    print(f"PASS thumbnails originals={thumbs} derivatives={derived}")

    placeholders = [entry for entry in entries if entry.get("placeholder_pixels")]
    offsets = 0
    for entry in placeholders[:120]:
        report = run_auto(str(SAMPLES / entry["file"]), network=False)
        assert not report["issues"] or all(issue["step"] != "extract" for issue in report["issues"]), report["issues"]
        offsets += report["facts"].get("camera_offset") is not None
    print(f"PASS exiftool_metadata files={min(120, len(placeholders))} offsets={offsets}")

    if not network:
        return
    zones = conflicts = light = 0
    for entry in commons:
        report = run_auto(str(SAMPLES / entry["file"]))
        found = keys(report)
        zones += "af_zone_match" in found or "af_utc_from_location" in found
        conflicts += "af_zone_mismatch" in found
        light += "af_light_match" in found
        assert "af_future_date" not in found, entry["file"]
    assert zones >= len(commons) * 0.7, (zones, len(commons))
    print(f"PASS network_correlation zones={zones} conflicts={conflicts} light_match={light} of {len(commons)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--network", action="store_true")
    args = parser.parse_args()
    warnings.filterwarnings("ignore")
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        offline_checks(folder)
        entries = manifest()
        if entries:
            sample_checks(entries, folder, args.network)
        else:
            print("SKIP samples: run scripts/fetch_photo_samples.py")
    print("photo geo runtime audit passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
