from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

from laitoxx.core.settings.network_manager import get_session
from laitoxx.shared.identifiers import ton_address

from ..domain.primitives import utc_now_iso
from .toncenter import OperationCancelled

CATALOG_URL = "https://raw.githubusercontent.com/tonkeeper/ton-assets/main/accounts.json"

EXCHANGES = {
    "binance": "binance",
    "okx": "okex",
    "bybit": "bybit_spot",
    "mexc": "mxc",
    "kucoin": "kucoin",
    "bitget": "bitget",
    "gate.io": "gate",
    "huobi": "huobi",
    "htx": "huobi",
    "kraken": "kraken",
}
COUNTRY_NOTE = "Country reported for the service by CoinGecko; not wallet-owner or cash-out location."


def exchange_id(label):
    for alias, identifier in EXCHANGES.items():
        if re.fullmatch(
            re.escape(alias) + r"(?:\s*(?:\d+|hot wallet|cold wallet|deposit|withdrawal))?", str(label).strip(), re.I
        ):
            return identifier
    return ""


class PublicLabelClient:
    def __init__(self, cache_dir: Path, cancelled=None, request_budget=24, session=None):
        self.cache_dir = Path(cache_dir)
        self.cancelled = cancelled or (lambda: False)
        self.remaining = max(0, min(100, request_budget))
        self.session = session or get_session()
        self.sources, self.disabled_hosts, self.memory = [], set(), {}
        self.last_request = 0.0
        self.labels = {}

    def _stamp(self, url):
        return next((row.get("fetched_at") for row in reversed(self.sources) if row.get("url") == url), None)

    def check(self):
        if self.cancelled():
            raise OperationCancelled("TONgue investigation cancelled")

    def _json(self, url, ttl=86400):
        self.check()
        if url in self.memory:
            return self.memory[url]
        path = self.cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        cached = None
        try:
            if path.stat().st_size <= 2_100_000:
                cached = json.loads(path.read_text(encoding="utf-8"))
                if 0 <= time.time() - cached["time"] < ttl:
                    self.sources.append({"url": url, "status": "cached", "fetched_at": cached["fetched_at"]})
                    self.memory[url] = cached["data"]
                    return cached["data"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        host = urlsplit(url).hostname
        if self.remaining <= 0 or host in self.disabled_hosts:
            self.sources.append({"url": url, "status": "budget_or_source_unavailable"})
            self.memory[url] = None
            return None
        self.remaining -= 1
        while time.monotonic() - self.last_request < 1.1:
            self.check()
            time.sleep(0.05)
        self.last_request = time.monotonic()
        try:
            with self.session.get(
                url,
                timeout=(5, 10),
                stream=True,
                headers={"Accept": "application/json", "User-Agent": "Laitoxx-TONgue/1"},
            ) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_content(65536):
                    self.check()
                    body.extend(chunk)
                    if len(body) > 2_000_000 or time.monotonic() - self.last_request > 20:
                        raise ValueError("Public metadata response exceeds limits")
                data = json.loads(body)
            stamp = utc_now_iso()
            self.sources.append({"url": url, "status": "ok", "fetched_at": stamp})
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"time": time.time(), "fetched_at": stamp, "data": data}), encoding="utf-8")
            except OSError:
                pass
            self.memory[url] = data
            return data
        except (requests.RequestException, ValueError) as error:
            self.disabled_hosts.add(host)
            self.sources.append({"url": url, "status": "error", "detail": str(error)[:200]})
            self.memory[url] = None
            return None

    def load_catalog(self):
        data = self._json(CATALOG_URL)
        if not isinstance(data, list):
            return
        for row in data:
            if not isinstance(row, dict) or not (address := ton_address(row.get("address") or "")):
                continue
            name = str(row.get("name") or "")
            self.labels[address] = {
                "address": address,
                "label": name,
                "exchange_id": exchange_id(name),
                "confidence": 0.9,
                "source": CATALOG_URL,
                "memo_required": bool(row.get("require_memo")),
                "country": None,
                "label_fetched_at": self._stamp(CATALOG_URL),
            }

    def lookup(self, address, *, remote=True):
        self.check()
        address = ton_address(address)
        if not address:
            return {}
        if address in self.labels:
            return self.labels[address]
        if not remote:
            return {}
        url = f"https://tonapi.io/v2/accounts/{address}"
        data = self._json(url)
        if not isinstance(data, dict) or ton_address(data.get("address") or "") != address:
            return {}
        label = str(data.get("name") or "")
        row = {
            "address": address,
            "label": label,
            "exchange_id": exchange_id(label),
            "confidence": 0.75,
            "source": url,
            "label_fetched_at": self._stamp(url),
            "memo_required": bool(data.get("memo_required")),
            "is_scam": bool(data.get("is_scam")),
            "country": None,
        }
        if row["is_scam"]:
            row["exchange_id"] = ""
        self.labels[address] = row
        return row

    def enrich_country(self, row):
        identifier = row.get("exchange_id")
        if not identifier:
            return row
        url = f"https://api.coingecko.com/api/v3/exchanges/{identifier}"
        data = self._json(url, ttl=7 * 86400)
        row.update(country_source=url, country_scope=COUNTRY_NOTE, country_fetched_at=self._stamp(url))
        if isinstance(data, dict) and data.get("name") and data.get("centralized") is True:
            row.update(country=data.get("country") or None, service_name=data["name"], service_url=data.get("url"))
        return row
