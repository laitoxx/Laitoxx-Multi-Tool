from __future__ import annotations

import atexit
import os
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from laitoxx.features.osint.telegram.service import TelegramWorker

PASSWORD_VARIABLE = "LAITOXX_TELEGRAM_PASSWORD"

_lock = threading.Lock()
_worker: TelegramWorker | None = None
_ask: Callable[[], str] | None = None


def set_password_source(ask: Callable[[], str]) -> None:
    global _ask
    _ask = ask


def telegram_worker() -> TelegramWorker:
    # I never accept the password as a parameter of a command: it would pass through the AI assistant and its history.
    # I import Telethon only here, so other commands start without it.
    global _worker
    from laitoxx.features.osint.telegram.errors import TelegramError
    from laitoxx.features.osint.telegram.service import TelegramWorker

    with _lock:
        if _worker is None:
            _worker = TelegramWorker()
            atexit.register(_worker.close)
        if not _worker.vault.exists:
            raise TelegramError("vault_missing")
        if not _worker.vault.unlocked:
            password = os.environ.get(PASSWORD_VARIABLE, "") or (_ask() if _ask else "")
            if not password:
                raise TelegramError("vault_locked")
            _worker.vault.unlock(password)
        return _worker
