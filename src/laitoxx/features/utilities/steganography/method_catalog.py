from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec

HAS_OPENCV = find_spec("cv2") is not None


@dataclass(frozen=True, slots=True)
class StegMethod:
    id: str
    label: str
    description: str
    extensions: tuple[str, ...]
    requires_password: bool = False
    extractable: bool = True
    available: bool = True
    unavailable_reason: str = ""


IMAGE_METHODS = (
    StegMethod(
        "LSB", "Standard", "Hides the message in tiny colour changes; you can choose colours and strength.", (".png", ".bmp")
    ),
    StegMethod(
        "PVD",
        "Neighbour pixels",
        "Hides the message in differences between neighbouring pixels.",
        (".png", ".bmp"),
    ),
    StegMethod(
        "DCT",
        "Survives compression",
        "Hides the message so it can survive saving as JPEG.",
        (".png", ".jpg", ".jpeg"),
        available=HAS_OPENCV,
        unavailable_reason="This method is not available on this computer." if not HAS_OPENCV else "",
    ),
    StegMethod(
        "SPREAD",
        "Spread with password",
        "Scatters the message across the picture using your password.",
        (".png",),
        True,
    ),
    StegMethod("PALETTE", "Palette images", "Hides the message in images with a limited colour palette.", (".png",)),
    StegMethod(
        "CHROMA",
        "Colour tone",
        "Hides the message in colour tone, keeping brightness unchanged.",
        (".png", ".bmp"),
        available=HAS_OPENCV,
        unavailable_reason="This method is not available on this computer." if not HAS_OPENCV else "",
    ),
    StegMethod(
        "PNGCHUNK", "Hidden file note", "Stores the message as a hidden note inside the PNG file.", (".png",)
    ),
    StegMethod(
        "F5",
        "JPEG with password",
        "Reads messages hidden in JPEG photos with a password.",
        (".jpg", ".jpeg"),
        True,
        available=False,
        unavailable_reason="This method is not available on this computer.",
    ),
    StegMethod(
        "TEXTOVERLAY",
        "Faint text",
        "Draws barely visible text into the picture; it can only be read by eye.",
        (".png",),
        extractable=False,
    ),
)

METHOD_BY_ID = {method.id: method for method in IMAGE_METHODS}
AUTO_METHOD_ID = "AUTO"


def get_method(method_id: str) -> StegMethod:
    try:
        return METHOD_BY_ID[method_id.upper()]
    except KeyError as exc:
        raise ValueError(f"Unknown steganography method: {method_id}") from exc


def method_choices(*, include_auto: bool = False) -> list[tuple[str, str]]:
    choices = [(method.id, method.label) for method in IMAGE_METHODS]
    if include_auto:
        choices.insert(0, (AUTO_METHOD_ID, "Try all applicable methods"))
    return choices
