from __future__ import annotations

import io
import os
import threading
from pathlib import Path

from PIL import Image

from laitoxx.core.settings.paths import CACHE_DIR, RESOURCES_DIR

TESSDATA_DIR = (RESOURCES_DIR / "tessdata") if os.getenv("LAITOXX_PORTABLE") == "1" else Path(CACHE_DIR) / "tessdata"
TESSDATA_URL = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/{name}.traineddata"
BASE_LANGUAGES = ("eng", "rus", "ukr")
CJK_LANGUAGES = ("chi_tra", "chi_sim", "jpn", "kor")
_LOCK = threading.Lock()


class OcrUnavailable(RuntimeError):
    pass


def installed_languages() -> set[str]:
    if not TESSDATA_DIR.exists():
        return set()
    return {path.stem for path in TESSDATA_DIR.glob("*.traineddata") if path.stat().st_size > 100_000}


def ensure_languages(names, *, download: bool = True) -> list[str]:
    TESSDATA_DIR.mkdir(parents=True, exist_ok=True)
    ready = installed_languages()
    missing = [name for name in names if name not in ready]
    if missing and download:
        from laitoxx.core.settings.network_manager import new_session

        with new_session() as session:
            for name in missing:
                response = session.get(TESSDATA_URL.format(name=name), timeout=120)
                if response.status_code == 200 and len(response.content) > 100_000:
                    temporary = TESSDATA_DIR / f"{name}.part"
                    temporary.write_bytes(response.content)
                    temporary.replace(TESSDATA_DIR / f"{name}.traineddata")
        ready = installed_languages()
    return [name for name in names if name in ready]


def read_text(image: Image.Image, languages, *, psm: int = 7) -> str:
    try:
        from kreuzberg import ExtractionConfig, OcrConfig, TesseractConfig, extract_bytes_sync
    except ImportError as error:
        raise OcrUnavailable("kreuzberg is not installed") from error
    language = "+".join(languages)
    if not language:
        raise OcrUnavailable("no OCR languages")
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, "PNG")
    config = ExtractionConfig(
        force_ocr=True,
        use_cache=False,
        ocr=OcrConfig(backend="tesseract", language=language,
                      tesseract_config=TesseractConfig(language=language, psm=psm, use_cache=False)),
    )
    with _LOCK:
        os.environ["TESSDATA_PREFIX"] = str(TESSDATA_DIR)
        try:
            result = extract_bytes_sync(buffer.getvalue(), "image/png", config)
        except Exception as error:
            raise OcrUnavailable(str(error)[:200]) from error
    return " ".join(str(result.content or "").split())
