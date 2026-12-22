from __future__ import annotations

import ssl
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

import requests

from laitoxx.core.settings.network_manager import new_session

USER_AGENT = "Mozilla/5.0 (Laitoxx Site Passport)"
PAGE_BYTES = 2_000_000
CONNECT_TIMEOUT = 8
READ_TIMEOUT = 15


@dataclass
class Reply:
    url: str
    status: int
    reason: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    set_cookies: list[str] = field(default_factory=list)
    redirects: list[dict] = field(default_factory=list)
    body: bytes = b""
    elapsed_ms: int = 0


def normalize_url(value: str) -> tuple[str, bool]:
    raw = (value or "").strip()
    if not raw:
        raise ValueError("Enter a website address")
    explicit = "://" in raw
    try:
        parts = urlsplit(raw if explicit else f"https://{raw}")
        host, port = parts.hostname or "", parts.port
    except ValueError as error:
        raise ValueError(f"Invalid website address: {raw}") from error
    if parts.scheme.casefold() not in {"http", "https"}:
        raise ValueError("Only HTTP and HTTPS addresses are supported")
    if not host or any(character.isspace() for character in host):
        raise ValueError(f"Invalid website address: {raw}")
    # I drop credentials and the fragment because the address is stored with the previous result.
    netloc = f"[{host}]" if ":" in host else host
    if port:
        netloc += f":{port}"
    return urlunsplit((parts.scheme.casefold(), netloc, parts.path or "/", parts.query, "")), explicit


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def same_site(first: str, second: str) -> bool:
    left, right = ((urlsplit(url).hostname or "").removeprefix("www.") for url in (first, second))
    return left == right or left.endswith(f".{right}") or right.endswith(f".{left}")


def is_untrusted(error: BaseException | None) -> bool:
    # I walk the wrapped causes because the message text depends on the system that verified the certificate.
    for _ in range(10):
        if error is None or isinstance(error, ssl.SSLCertVerificationError):
            break
        nested = getattr(error, "reason", None) or next(iter(error.args), None)
        error = nested if isinstance(nested, BaseException) else error.__cause__
    return isinstance(error, ssl.SSLCertVerificationError)


def _set_cookies(response) -> list[str]:
    raw = getattr(response.raw, "headers", None)
    return list(raw.getlist("Set-Cookie")) if hasattr(raw, "getlist") else []


class Client:
    def __init__(self) -> None:
        self._local = threading.local()
        self._sessions: list[requests.Session] = []

    @property
    def session(self) -> requests.Session:
        # I give every thread its own session because parallel handshakes on one truststore context can skip verification.
        session = getattr(self._local, "session", None)
        if session is None:
            session = self._local.session = new_session()
            session.headers["User-Agent"] = USER_AGENT
            self._sessions.append(session)
        return session

    def get(self, url: str, *, limit: int = 65536, follow: bool = False, headers: dict | None = None) -> Reply:
        started = time.perf_counter()
        with self.session.get(
            url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT), allow_redirects=follow, stream=True, headers=headers
        ) as response:
            elapsed = round((time.perf_counter() - started) * 1000)
            return Reply(
                url=response.url,
                status=response.status_code,
                reason=response.reason or "",
                headers={name.casefold(): value for name, value in response.headers.items()},
                set_cookies=[line for item in (*response.history, response) for line in _set_cookies(item)],
                redirects=[{"status": item.status_code, "url": item.url} for item in response.history],
                body=self._read(response, limit),
                elapsed_ms=elapsed,
            )

    @staticmethod
    def _read(response, limit: int) -> bytes:
        body = bytearray()
        deadline = time.monotonic() + READ_TIMEOUT
        try:
            for chunk in response.iter_content(16384):
                body.extend(chunk)
                if len(body) >= limit or time.monotonic() > deadline:
                    break
        except requests.exceptions.RequestException:
            # I keep the part already received because headers and leading markup are enough for the checks.
            pass
        return bytes(body[:limit])

    def close(self) -> None:
        for session in self._sessions:
            session.close()
