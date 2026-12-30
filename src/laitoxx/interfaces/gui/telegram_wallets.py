from __future__ import annotations

from PyQt6.QtWidgets import QMenu

from laitoxx.app.telegram_network import label
from laitoxx.interfaces.gui.motion import AnimatedButton as QPushButton
from laitoxx.interfaces.gui.telegram_common import tr

_SHOWN = 40


class TelegramWallets:
    def _wallet_button(self) -> QPushButton:
        self.wallets = QPushButton(tr("wallets_menu"))
        self.wallets.clicked.connect(self._open_wallets)
        self.wallets.hide()
        return self.wallets

    def _wallet_rows(self) -> list[tuple[str, str]]:
        report = self.report or {}
        people = [report["source"], *report["people"], *report["places"]] if "people" in report else []
        return [(label(item), address) for item in people for address in item["wallets"]]

    def _show_wallets(self) -> None:
        self.wallets.setVisible(bool(self._wallet_rows()))

    def _wallet_menu(self) -> QMenu:
        menu, rows = QMenu(self), self._wallet_rows()
        check = menu.addAction(tr("check_transfers"), self.check_transfers)
        check.setEnabled(len({name for name, _address in rows}) > 1)
        menu.addSeparator()
        for name, address in rows[:_SHOWN]:
            action = menu.addAction(tr("open_in_tongue", name=name, wallet=f"{address[:6]}...{address[-4:]}"))
            action.triggered.connect(lambda _checked=False, wallet=address: self.open_in_tongue(wallet))
        return menu

    def _open_wallets(self) -> None:
        self._wallet_menu().popup(self.wallets.mapToGlobal(self.wallets.rect().bottomLeft()))

    def check_transfers(self) -> None:
        if self.job is not None or not self.report:
            return
        from laitoxx.app.telegram_ton import with_transfers

        previous = self.report
        self._cancel.clear()
        self.start_button.setText(tr("cancel"))
        self.wallets.setEnabled(False)
        self.status.setText(tr("checking_transfers"))
        self.start_job(lambda: with_transfers(previous, self._cancel.is_set), self._transfers_done, self._transfers_failed)

    def _transfers_done(self, report: dict) -> None:
        self.wallets.setEnabled(True)
        self._done(report)
        self.status.setText(tr("ton_check", **report["ton_check"]))

    def _transfers_failed(self, error: Exception) -> None:
        self.wallets.setEnabled(True)
        self.start_button.setText(tr("start"))
        self.status.setText(str(error))

    def open_in_tongue(self, wallet: str) -> None:
        # I only fill in the wallet: the user starts the investigation, because it sends the address to TON services.
        from laitoxx.interfaces.gui.tongue_window import TongueWindow

        host = self.window().parent()
        controller = getattr(host, "input_controller", None)
        if controller is None:
            return
        controller._show_modeless(lambda: TongueWindow(host, theme_data=host.theme_data), "_tongue_window", "Tongue")
        window = host._tongue_window
        window.kind_combo.setCurrentIndex(window.kind_combo.findData("wallet"))
        window.target_input.setText(wallet)
