from __future__ import annotations

import hashlib
import os

from laitoxx.core.settings.network_manager import get_session
from laitoxx.core.settings.paths import CACHE_DIR

_CACHE_DIR = str(CACHE_DIR / "username_osint" / "avatars")


_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"


class AvatarDownloader:


    def __init__(self, cache_dir: str | None = None, proxy: dict | None = None):
        self.cache_dir = cache_dir or _CACHE_DIR
        self.proxy = proxy
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_key(self, username: str, site_name: str) -> str:

        raw = f"{username}@{site_name}".lower()
        return hashlib.md5(raw.encode()).hexdigest()

    def _cache_path(self, username: str, site_name: str) -> str:

        key = self._cache_key(username, site_name)
        return os.path.join(self.cache_dir, f"{key}.jpg")

    def get_cached(self, username: str, site_name: str) -> str | None:

        path = self._cache_path(username, site_name)
        return path if os.path.exists(path) else None

    def download(self, url: str, username: str, site_name: str) -> str | None:

        cached = self.get_cached(username, site_name)
        if cached:
            return cached

        path = self._cache_path(username, site_name)
        partial = path + ".part"
        try:
            import time
            started = time.monotonic()
            with get_session().get(url, headers={"User-Agent": _UA}, timeout=10, stream=True) as resp:
                if resp.status_code != 200:
                    return None
                content_type = resp.headers.get("Content-Type", "")
                if "image" not in content_type and "octet" not in content_type:
                    return None
                size = 0
                with open(partial, "wb") as output:
                    for chunk in resp.iter_content(8192):
                        size += len(chunk)
                        if size > 5_000_000 or time.monotonic() - started > 20:
                            return None
                        output.write(chunk)
                if size < 100:
                    return None
                os.replace(partial, path)
                return path
        except Exception:
            return None
        finally:
            try:
                os.remove(partial)
            except OSError:
                pass

    def download_all(self, avatar_urls: dict[str, str], username: str) -> dict[str, str]:

        result = {}
        for site_name, url in avatar_urls.items():
            path = self.download(url, username, site_name)
            if path:
                result[site_name] = path
        return result

    def clear_cache(self):

        if os.path.isdir(self.cache_dir):
            for f in os.listdir(self.cache_dir):
                fp = os.path.join(self.cache_dir, f)
                if os.path.isfile(fp):
                    os.remove(fp)
