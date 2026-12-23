from __future__ import annotations

import ipaddress
import re
import threading
import time
from urllib.parse import urljoin, urlsplit
from weakref import WeakValueDictionary

import requests

from laitoxx.core.settings.network_manager import get_session

from .models import LookupCancelled, Page

_HOST_LOCK = threading.Lock()
_HOSTS = WeakValueDictionary()


class FetchError(Exception):
    pass


def check_public_url(url):
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password or parsed.port not in {None, 80, 443}:
        raise FetchError("invalid_url")
    if not host or "." not in host or host.endswith((".local", ".localhost", ".internal")):
        raise FetchError("invalid_url")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if not address.is_global:
        raise FetchError("invalid_url")
    return host


class Transport:
    def __init__(self, cancelled=None, *, budget=30):
        self.cancelled = cancelled or (lambda: False)
        self.deadline = time.monotonic() + budget

        shared = get_session()
        self.session = requests.Session()
        self.session.proxies.update(shared.proxies)
        self.session.verify = shared.verify
        self.session.trust_env = shared.trust_env
        self.session.headers.update({"User-Agent": "Laitoxx/1.0 (public contact lookup)",
                                     "Accept": "text/html,application/json;q=0.9,*/*;q=0.5"})

    def check(self):
        if self.cancelled():
            raise LookupCancelled()
        if time.monotonic() >= self.deadline:
            raise FetchError("timeout")

    def close(self):
        self.session.close()

    def _guarded(self, url, limit, **options):
        self.check()
        host = check_public_url(url)
        with _HOST_LOCK:
            gate = _HOSTS.setdefault(host, threading.BoundedSemaphore(2))
        while not gate.acquire(timeout=0.1):
            self.check()
        try:
            return self._request(url, limit, **options)
        finally:
            gate.release()

    def download(self, url, *, limit=2_000_000):
        for _ in range(5):
            response_data = self._guarded(url, limit)
            status, headers, data, final = response_data
            if status in {301, 302, 303, 307, 308} and headers.get("Location"):
                url = urljoin(final, headers["Location"])
                continue
            return response_data
        raise FetchError("redirect_limit")

    def probe(self, url, payload=None, *, form=False, headers=None):
        # I keep error bodies and follow no redirects because the answer to an address check is the first response.
        body = {} if payload is None else {"data" if form else "json": payload}
        status, received, data, final = self._guarded(url, 500_000, method="GET" if payload is None else "POST",
                                                      keep_errors=True, headers=headers or {}, **body)
        return Page(final, status, data.decode("utf-8", errors="replace"), received.get("Content-Type", ""))

    def _request(self, url, limit, method="GET", keep_errors=False, **body):
        try:
            remaining = max(0.1, self.deadline - time.monotonic())
            with self.session.request(method, url, stream=True, allow_redirects=False, **body,
                                      timeout=(min(5, remaining), min(8, remaining))) as response:
                if not keep_errors and (response.status_code in {401, 403, 407, 429, 451} or response.status_code >= 500):
                    return response.status_code, response.headers, b"", response.url
                if int(response.headers.get("Content-Length", "0")) > limit:
                    raise FetchError("response_too_large")
                data = bytearray()
                for chunk in response.iter_content(16384):
                    self.check()
                    data.extend(chunk)
                    if len(data) > limit:
                        raise FetchError("response_too_large")
                return response.status_code, response.headers, bytes(data), response.url
        except requests.Timeout as exc:
            raise FetchError("timeout") from exc
        except requests.RequestException as exc:
            raise FetchError("network_error") from exc

    def get(self, url):
        status, headers, data, final = self.download(url)
        content_type = headers.get("Content-Type", "")
        charset = re.search(r"charset=[\"']?([\w-]+)", content_type, re.I)
        meta = re.search(rb"charset=[\"']?([\w-]+)", data[:4096], re.I)
        encoding = charset.group(1) if charset else meta.group(1).decode() if meta else "utf-8"
        try:
            text = data.decode(encoding)
        except (LookupError, UnicodeError):
            text = data.decode("utf-8", errors="replace")
        return Page(final, status, text, content_type)
