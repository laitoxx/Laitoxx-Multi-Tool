from __future__ import annotations

import base64
import hashlib
import io
import threading
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

try:
    from PIL import Image

    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import imagehash as _imagehash

    HAS_IMAGEHASH = True
except ImportError:
    HAS_IMAGEHASH = False

try:
    import requests as _requests

    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False


def pil_to_qpixmap(pil_img: Image.Image):

    from PIL.ImageQt import ImageQt
    from PyQt6.QtGui import QPixmap

    return QPixmap.fromImage(ImageQt(pil_img.convert("RGBA")))


_SEARCH_ENGINE_MAP: dict[str, str] = {
    "Yandex": "https://yandex.ru/images/search?rpt=imageview&url={enc}",
    "Google Lens": "https://lens.google.com/uploadbyurl?url={enc}",
    "Bing": "https://www.bing.com/images/search?view=detailv2&iss=sbi&q=imgurl:{enc}",
    "SauceNao": "https://saucenao.com/search.php?url={enc}",
    "IQDB": "https://iqdb.org/?url={enc}",
    "Ascii2D": "https://ascii2d.net/search/url/{enc}",
    "TraceMoe": "https://trace.moe/?url={enc}",
    "Baidu": "https://image.baidu.com/search/index?tn=baiduimage&word={enc}",
    "Sogou": "https://pic.sogou.com/ris?query={enc}",
    "TinEye": "https://tineye.com/search?url={enc}",
}


class ImageWorker(QObject):
    def __init__(self):
        super().__init__()
        self.cancelled = threading.Event()

    def cancel(self):
        self.cancelled.set()


class SearchWorker(ImageWorker):
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, pil_img: Image.Image, engines: list[str]) -> None:
        super().__init__()
        self._img = pil_img
        self._engines = engines

    def run(self) -> None:
        import traceback
        import urllib.parse

        if self.cancelled.is_set():
            self.finished.emit({})
            return
        try:
            buf = io.BytesIO()
            self._img.convert("RGB").save(buf, "JPEG", quality=90)
            b64 = base64.b64encode(buf.getvalue()).decode()

            if self.cancelled.is_set():
                self.finished.emit({})
                return
            upload_url = ""
            if HAS_REQUESTS:
                try:
                    resp = _requests.post(
                        "https://reverseimg.net/api/upload",
                        json={"imageBase64": b64},
                        headers={
                            "User-Agent": "Mozilla/5.0 LAITOXX/2.2",
                            "Content-Type": "application/json",
                        },
                        timeout=15,
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                    upload_url = payload.get("url", "") if isinstance(payload, dict) else ""
                    parsed = urllib.parse.urlsplit(upload_url)
                    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                        raise ValueError("Upload service returned no valid image URL")
                except Exception as e:
                    self.error.emit(f"Ошибка загрузки: {e}")
                    return

            if self.cancelled.is_set():
                self.finished.emit({})
                return
            enc = urllib.parse.quote(upload_url, safe="")
            urls = {eng: tpl.format(enc=enc) for eng, tpl in _SEARCH_ENGINE_MAP.items() if eng in self._engines}
            self.finished.emit(urls)
        except Exception:
            self.error.emit(traceback.format_exc())


_CRYPTO_HASHES: tuple[tuple[str, Any], ...] = (
    ("MD5", hashlib.md5),
    ("SHA-1", hashlib.sha1),
    ("SHA-256", hashlib.sha256),
    ("SHA-512", hashlib.sha512),
    ("BLAKE2b", hashlib.blake2b),
)

_PERCEPTUAL_HASHES: tuple[str, ...] = ("pHash", "aHash", "dHash", "wHash")


class HashWorker(ImageWorker):
    finished = pyqtSignal(dict)

    def __init__(self, path: str, pil_img: Image.Image) -> None:
        super().__init__()
        self._path = path
        self._img = pil_img

    def run(self) -> None:
        result: dict[str, str] = {}

        try:
            hashes = {name: fn() for name, fn in _CRYPTO_HASHES}
            with open(self._path, "rb") as fh:
                for block in iter(lambda: fh.read(1024 * 1024), b""):
                    if self.cancelled.is_set():
                        self.finished.emit({})
                        return
                    for digest in hashes.values():
                        digest.update(block)
            result.update((name, digest.hexdigest()) for name, digest in hashes.items())
        except Exception as e:
            result["error_crypto"] = str(e)

        if self.cancelled.is_set():
            self.finished.emit({})
            return
        if HAS_IMAGEHASH and self._img:
            try:
                result["pHash"] = str(_imagehash.phash(self._img))
                result["aHash"] = str(_imagehash.average_hash(self._img))
                result["dHash"] = str(_imagehash.dhash(self._img))
                result["wHash"] = str(_imagehash.whash(self._img))
            except Exception:
                for h in _PERCEPTUAL_HASHES:
                    result[h] = "требуется imagehash"
        else:
            for h in _PERCEPTUAL_HASHES:
                result[h] = "требуется imagehash"

        self.finished.emit(result)


from ._image_forensics import ImageForensicsMixin


class ForensicsWorker(ImageForensicsMixin, ImageWorker):
    finished = pyqtSignal(dict)
    progress = pyqtSignal(int)

    def __init__(
        self,
        pil_img: Image.Image,
        path: str,
        checks: dict[str, bool],
    ) -> None:
        super().__init__()
        self._img = pil_img
        self._path = path
        self._checks = checks

    def run(self) -> None:
        report: dict[str, Any] = {}
        total = sum(1 for v in self._checks.values() if v)
        if total == 0:
            self.finished.emit(report)
            return

        step = 0

        def _advance() -> None:
            nonlocal step
            step += 1
            self.progress.emit(int(step / total * 100))

        _check_map = {
            "authenticity": self._analyze_authenticity,
            "exif": self._analyze_exif,
            "ela": self._analyze_ela,
            "clone": self._analyze_clone,
            "noise": self._analyze_noise,
            "color": self._analyze_color,
        }

        for key, analyzer in _check_map.items():
            if self.cancelled.is_set():
                self.finished.emit({})
                return
            if self._checks.get(key) and HAS_PIL:
                try:
                    report[key] = analyzer()
                except Exception as e:
                    report[key] = {"error": str(e)}
                _advance()

        self.finished.emit(report)
