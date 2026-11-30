from __future__ import annotations

import threading
import time

import requests

from laitoxx.core.settings.network_manager import new_session

from .config import LeakOsintConfig, load_config, remember_requests_left

API_URL = "https://leakosintapi.com/"
_RATE_LOCK = threading.Lock()
_NEXT_SLOT = 0.0


class LeakOsintError(Exception):
    def __init__(self, message: str, code: str = "api_error"):
        super().__init__(message)
        self.code = code


def _wait_for_slot(cancelled) -> None:
    global _NEXT_SLOT
    with _RATE_LOCK:
        while time.monotonic() < _NEXT_SLOT:
            if cancelled and cancelled():
                raise LeakOsintError("Cancelled", "cancelled")
            time.sleep(min(0.1, _NEXT_SLOT - time.monotonic()))
        _NEXT_SLOT = time.monotonic() + 0.4


def search(query: str, *, config: LeakOsintConfig | None = None, cancelled=None, timeout: float = 90) -> dict:
    config = config or load_config()
    token = config.effective_token
    if not token:
        raise LeakOsintError("LeakOSINT API token is not configured", "no_token")
    query = " ".join(str(query or "").split())
    if not query:
        raise LeakOsintError("Empty query", "empty_query")
    payload = {"token": token, "request": query, "limit": config.limit, "lang": config.lang, "type": "json"}
    last_error = ""
    for attempt in range(2):
        _wait_for_slot(cancelled)
        try:
            with new_session() as session:
                response = session.post(API_URL, json=payload, timeout=timeout)
        except requests.Timeout as error:
            raise LeakOsintError("LeakOSINT did not answer in time", "timeout") from error
        except requests.RequestException as error:
            raise LeakOsintError(f"Connection failed: {error}", "network") from error
        if response.status_code >= 500 and attempt == 0:
            last_error = f"HTTP {response.status_code}"
            if cancelled and cancelled():
                raise LeakOsintError("Cancelled", "cancelled")
            time.sleep(2)
            continue
        try:
            data = response.json()
        except ValueError as error:
            raise LeakOsintError(f"Unexpected response (HTTP {response.status_code})", "bad_response") from error
        if not isinstance(data, dict):
            raise LeakOsintError("Unexpected response format", "bad_response")
        message = data.get("Error code") or data.get("error")
        if message or str(data.get("Status", "")).casefold() == "error":
            text = str(message or "LeakOSINT API error")
            code = "rate_limited" if "too many" in text.casefold() else "invalid_token" if "token" in text.casefold() else "api_error"
            raise LeakOsintError(text, code)
        remember_requests_left(data.get("free_requests_left"))
        return data
    raise LeakOsintError(f"LeakOSINT is unavailable ({last_error})", "unavailable")
