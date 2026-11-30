from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass

from laitoxx.core.settings.app_settings import settings

ENV_TOKEN = "LEAKOSINT_TOKEN"
_DATE = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}")
LANGUAGES = ("ru", "en", "uk", "tr", "de", "es", "fr")


@dataclass
class LeakOsintConfig:
    token: str = ""
    limit: int = 100
    lang: str = "ru"
    use_in_email: bool = True
    use_in_phone: bool = True
    geocode_addresses: bool = True
    requests_left: int | None = None

    @property
    def effective_token(self) -> str:
        return os.getenv(ENV_TOKEN, "").strip() or self.token.strip()

    @property
    def configured(self) -> bool:
        return bool(self.effective_token)


def load_config() -> LeakOsintConfig:
    stored = settings.integrations.get("leakosint")
    config = LeakOsintConfig()
    if isinstance(stored, dict):
        for key, value in stored.items():
            if hasattr(config, key):
                setattr(config, key, value)
    config.limit = max(100, min(10000, int(config.limit or 100)))
    if config.lang not in LANGUAGES:
        config.lang = "ru"
    return config


def save_config(config: LeakOsintConfig) -> None:
    integrations = settings.integrations
    integrations["leakosint"] = asdict(config)
    settings.integrations = integrations


def remember_requests_left(value) -> None:
    try:
        remaining = int(value)
    except (TypeError, ValueError):
        return
    config = load_config()
    if config.requests_left != remaining:
        config.requests_left = remaining
        save_config(config)


def is_configured() -> bool:
    return load_config().configured


def word_complexity(query: str) -> int:
    quoted = re.findall(r'"[^"]+"', query)
    rest = re.sub(r'"[^"]+"', " ", query).split()
    count = len(quoted)
    for word in rest:
        if _DATE.fullmatch(word):
            continue
        if word.isdigit():
            count += len(word) >= 6
        else:
            count += len(word) >= 4
    if count <= 1:
        return 1
    return {2: 5, 3: 16}.get(count, 40)


def estimated_price(query: str, limit: int) -> float:
    return 0.0002 * (5 + (limit * word_complexity(query)) ** 0.5)
