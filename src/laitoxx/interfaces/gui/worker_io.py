import builtins
import io
import re
import threading

from PyQt6 import sip
from PyQt6.QtCore import QObject, QThread

# I retain running threads until completion to prevent destruction during execution.

_zombie_threads = []


def stop_and_detach_thread(thread: QThread, worker=None):
    if thread is None or sip.isdeleted(thread):
        return
    if worker is not None and hasattr(worker, "cancel") and (not isinstance(worker, QObject) or not sip.isdeleted(worker)):
        worker.cancel()
    if not thread.isRunning():
        return
    thread.requestInterruption()
    thread.quit()
    thread.setParent(None)
    if thread not in _zombie_threads:
        thread._detached_worker = worker
        _zombie_threads.append(thread)
        thread.finished.connect(lambda: _release_thread(thread))


def _release_thread(thread):
    if thread in _zombie_threads:
        _zombie_threads.remove(thread)
    thread._detached_worker = None
    if not sip.isdeleted(thread):
        thread.deleteLater()


def remove_ansi_codes(text):
    return re.sub(r"(\x9B|\x1B\[)[0-?]*[ -/]*[@-~]", "", text)


_input_local = threading.local()

_original_input = builtins.input


def _thread_local_input(prompt=""):
    value = getattr(_input_local, "value", None)
    if value is not None:
        return value
    return _original_input(prompt)


builtins.input = _thread_local_input


class _InputOverride:


    def __init__(self, value):
        self._value = value
        self._prev = None

    def __enter__(self):
        self._prev = getattr(_input_local, "value", None)
        _input_local.value = self._value
        return self

    def __exit__(self, *_):
        _input_local.value = self._prev


class SignalWriter(io.TextIOBase):
    def __init__(self, emit, transform=None, max_buffer=4096, cancel_event=None):
        self._emit = emit
        self._transform = transform or (lambda s: s)
        self._max_buffer = max(512, int(max_buffer))
        self._buf = []
        self._size = 0
        self._cancel_event = cancel_event

    def write(self, s):
        if self._cancel_event and self._cancel_event.is_set():
            return 0
        if not s:
            return 0
        self._buf.append(s)
        self._size += len(s)
        if "\n" in s or self._size >= self._max_buffer:
            self.flush()
        return len(s)

    def flush(self):
        if self._cancel_event and self._cancel_event.is_set():
            self._buf.clear()
            self._size = 0
            return
        if not self._buf:
            return
        text = "".join(self._buf)
        self._buf.clear()
        self._size = 0
        text = self._transform(text)
        if text:
            self._emit(text)
