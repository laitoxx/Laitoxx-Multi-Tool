from collections import deque
from time import perf_counter

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import QPlainTextEdit

from laitoxx.core.settings.app_settings import settings


class BufferedPlainTextEdit(QPlainTextEdit):


    MAX_PENDING_CHARS = 1_048_576
    MAX_DOCUMENT_CHARS = 1_048_576
    FLUSH_INTERVAL_MS = 16
    CHARS_PER_TICK = 65_536
    TARGET_INSERT_MS = 4.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setMaximumBlockCount(2000)
        self._pending: deque[str] = deque()
        self._pending_chars = 0
        self._tick_limit = 8192
        self._power_saving = False
        self._normal_wrap = self.lineWrapMode()
        self._target_insert_ms = self.TARGET_INSERT_MS
        self._flush_timer = QTimer(self)
        self._flush_timer.setSingleShot(True)
        self._flush_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._flush_timer.setInterval(self.FLUSH_INTERVAL_MS)
        self._flush_timer.timeout.connect(self._flush_tick)
        self.set_power_saving(settings.performance_mode)

    def set_power_saving(self, enabled):
        if enabled and not self._power_saving:
            self._normal_wrap = self.lineWrapMode()
            self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        elif not enabled and self._power_saving:
            self.setLineWrapMode(self._normal_wrap)
        self._power_saving = enabled
        self._target_insert_ms = 8.0 if enabled else self.TARGET_INSERT_MS
        self._flush_timer.setTimerType(Qt.TimerType.CoarseTimer if enabled else Qt.TimerType.PreciseTimer)
        self._flush_timer.setInterval(80 if enabled else self.FLUSH_INTERVAL_MS)
        self._flush_timer.stop()
        self._schedule_flush()

    def _schedule_flush(self):
        if self._pending and not self._flush_timer.isActive() and (not self._power_saving or self.isVisible()):
            self._flush_timer.start()

    def hideEvent(self, event):
        if self._power_saving:
            self._flush_timer.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._schedule_flush()

    def append_text(self, text: str) -> None:
        if not text:
            return
        text = text[-self.MAX_PENDING_CHARS :]
        self._pending.append(text)
        self._pending_chars += len(text)


        while self._pending_chars > self.MAX_PENDING_CHARS:
            first = self._pending.popleft()
            excess = self._pending_chars - self.MAX_PENDING_CHARS
            if len(first) > excess:
                self._pending.appendleft(first[excess:])
                self._pending_chars -= excess
            else:
                self._pending_chars -= len(first)
        self._schedule_flush()

    def flush_pending(self) -> None:
        self._flush_timer.stop()
        if not self._pending:
            return
        text = "".join(self._pending)
        self._pending.clear()
        self._pending_chars = 0
        self._insert_text(text)

    def _flush_tick(self) -> None:
        started = perf_counter()
        parts = []
        remaining = self._tick_limit
        while self._pending and remaining:
            part = self._pending.popleft()
            if len(part) > remaining:
                self._pending.appendleft(part[remaining:])
                part = part[:remaining]
            parts.append(part)
            remaining -= len(part)
            self._pending_chars -= len(part)
        if parts:
            self._insert_text("".join(parts))
            elapsed_ms = max(0.1, (perf_counter() - started) * 1000)


            ratio = max(0.25, min(2.0, self._target_insert_ms / elapsed_ms))
            self._tick_limit = max(1024, min(self.CHARS_PER_TICK, int(self._tick_limit * ratio)))
        self._schedule_flush()

    def _insert_text(self, text: str) -> None:
        scrollbar = self.verticalScrollBar()
        follow = scrollbar.value() >= scrollbar.maximum() - 1
        position = scrollbar.value()
        cursor = QTextCursor(self.document())
        excess = self.document().characterCount() - 1 + len(text) - self.MAX_DOCUMENT_CHARS
        if excess > 0:
            cursor.setPosition(0)
            cursor.setPosition(min(excess, self.document().characterCount() - 1), QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)


        scrollbar.setValue(scrollbar.maximum() if follow else position)

    def _discard_pending(self) -> None:
        self._flush_timer.stop()
        self._pending.clear()
        self._pending_chars = 0

    def clear(self) -> None:
        self._discard_pending()
        super().clear()

    def setPlainText(self, text: str) -> None:
        self._discard_pending()
        super().setPlainText(text[-self.MAX_DOCUMENT_CHARS :])

    def toPlainText(self) -> str:
        # I flush queued text before export so the report contains the complete result.
        self.flush_pending()
        return super().toPlainText()
