from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QThread, pyqtSignal

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.telegram.errors import TelegramError


def tr(key: str, **values) -> str:
    return translator.get(f"tg_{key}", **values)


def error_text(error: Exception) -> str:
    if isinstance(error, TelegramError):
        return tr(f"error_{error.code}", **error.values)
    return str(error) or type(error).__name__


class Job(QThread):
    done = pyqtSignal(object)
    failed = pyqtSignal(object)

    def __init__(self, work: Callable, parent=None):
        super().__init__(parent)
        self.work = work

    def run(self) -> None:
        try:
            result = self.work()
        except Exception as error:
            self.failed.emit(error)
        else:
            self.done.emit(result)


class JobOwner:
    # I keep one job at a time and wait for it on close, so a thread never outlives its window.
    job: Job | None = None

    def start_job(self, work: Callable, done: Callable, failed: Callable) -> None:
        if self.job is not None:
            return
        self.job = Job(work, self)

        def finish(handler: Callable, value) -> None:
            job, self.job = self.job, None
            if job is not None:
                job.finished.connect(job.deleteLater)
            handler(value)

        self.job.done.connect(lambda value: finish(done, value))
        self.job.failed.connect(lambda error: finish(failed, error))
        self.job.start()

    def stop_job(self) -> None:
        if self.job is not None:
            job, self.job = self.job, None
            job.blockSignals(True)
            job.wait(40_000)
