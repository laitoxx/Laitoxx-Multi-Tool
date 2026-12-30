from __future__ import annotations

import sys

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.app_settings import settings
from laitoxx.core.settings.paths import TELEGRAM_VAULT_FILE
from laitoxx.features.osint.telegram.errors import TelegramError
from laitoxx.features.osint.telegram.vault import Vault
from laitoxx.shared.secret_channel import read_channel, send_secret


def main() -> int:
    channel = read_channel()
    application = QApplication(sys.argv[:1])
    translator.set_language(settings.language)
    note = translator.get("tg_prompt")
    while True:
        dialog = QInputDialog()
        dialog.setWindowTitle("Laitoxx: Telegram Worker")
        dialog.setLabelText(note)
        dialog.setTextEchoMode(QLineEdit.EchoMode.Password)
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        if not dialog.exec():
            return 1
        password = dialog.textValue()
        try:
            Vault(TELEGRAM_VAULT_FILE).unlock(password)
        except TelegramError as error:
            note = translator.get(f"tg_error_{error.code}", **error.values) + "\n" + translator.get("tg_prompt")
            continue
        send_secret(channel, password)
        application.quit()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
