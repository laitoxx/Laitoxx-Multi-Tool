from __future__ import annotations

from PIL import ExifTags, Image

from ..geo.exif_gps import gps_from_pil
from .astro import parse_exif_datetime
from .optics import field_of_view

_EXIF_IFD = 0x8769


def read_exif(image: Image.Image) -> dict:
    output: dict = {}
    try:
        exif = image.getexif()
    except Exception:
        return output
    if not exif:
        return output
    for key, value in exif.items():
        output[ExifTags.TAGS.get(key, str(key))] = value
    try:
        for key, value in exif.get_ifd(_EXIF_IFD).items():
            output[ExifTags.TAGS.get(key, str(key))] = value
    except Exception:
        pass
    return output


def photo_context(path: str) -> dict:
    with Image.open(path) as image:
        image.load()
        exif = read_exif(image)
        gps = gps_from_pil(image)
        width, height = image.size
        exif_bytes = image.info.get("exif", b"")
        file_format = image.format or ""
    original = str(exif.get("DateTimeOriginal") or exif.get("DateTime") or "")
    offset = str(exif.get("OffsetTimeOriginal") or exif.get("OffsetTime") or "")
    moment = parse_exif_datetime(original, offset)
    return {
        "exif": {key: str(value)[:200] for key, value in exif.items() if not isinstance(value, bytes)},
        "exif_raw": exif,
        "exif_bytes": exif_bytes,
        "gps": gps,
        "width": width,
        "height": height,
        "format": file_format,
        "datetime": moment,
        "datetime_has_zone": moment is not None and moment.tzinfo is not None,
        "datetime_text": original,
        "offset": offset,
        "fov": field_of_view(exif, width, height),
        "camera": " ".join(part for part in (str(exif.get("Make", "")).strip(), str(exif.get("Model", "")).strip()) if part),
    }
