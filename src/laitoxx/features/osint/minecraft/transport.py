from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from laitoxx.shared.execution import JobControl

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CHALLENGE_MARKERS = (
    "just a moment...", "cf-chl-bypass", "challenge-platform", "checking your browser", "attention required! | cloudflare",
    "ddos-guard", "hcaptcha", "g-recaptcha", "turnstile", "please complete the security check",
)
MAX_BODY = 4_000_000


@dataclass
class Fetch:
    url: str
    status: int = 0
    content: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    final_url: str = ""
    error: str = ""
    elapsed_ms: int = 0

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300 and not self.blocked

    @property
    def blocked(self) -> bool:
        if self.status in (403, 429, 503) or self.headers.get("cf-mitigated") == "challenge":
            return True
        snippet = self.content[:4000].decode("utf-8", errors="ignore").lower()
        if "<title>just a moment" in snippet:
            return True
        return self.status >= 400 and any(marker in snippet for marker in CHALLENGE_MARKERS)

    def json(self) -> Any:
        try:
            return json.loads(self.content.decode("utf-8", errors="replace"))
        except ValueError:
            return None

    def state(self) -> str:
        if self.error:
            return "error"
        if self.status == 429:
            return "rate_limited"
        if self.blocked:
            return "blocked"
        if self.status == 404:
            return "not_found"
        return "ok" if self.ok else f"http_{self.status}"


class Transport:
    def __init__(self, control: JobControl | None = None, timeout: float = 12.0):
        from laitoxx.core.settings.network_manager import new_session

        self.control = control or JobControl()
        self.timeout = timeout
        self.session = new_session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9",
                                     "Accept": "text/html,application/json;q=0.9,image/avif,image/webp,*/*;q=0.8"})

    def get(self, url: str, *, timeout: float | None = None, headers: dict | None = None, redirects: bool = True,
            limit: int = MAX_BODY) -> Fetch:
        self.control.checkpoint()
        started = time.monotonic()
        result = Fetch(url)
        try:
            with self.session.get(url, timeout=timeout or self.timeout, headers=headers, allow_redirects=redirects, stream=True) as response:
                body = bytearray()
                for chunk in response.iter_content(65536):
                    body.extend(chunk)
                    if len(body) > limit:
                        break
                result.status, result.content = response.status_code, bytes(body[:limit])
                result.headers = {key.lower(): value for key, value in response.headers.items()}
                result.final_url = response.url
        except Exception as error:
            result.error = f"{type(error).__name__}: {error}"[:300]
        result.elapsed_ms = int((time.monotonic() - started) * 1000)
        return result

    def close(self) -> None:
        self.session.close()
