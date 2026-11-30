from __future__ import annotations

import weakref

from PyQt6 import sip
from PyQt6.QtCore import QObject, Qt, QThread

_live_tasks = set()


class WorkerTask(QObject):
    def __init__(self, owner, worker, *, result=None, error=None, progress=None, update=None):
        super().__init__()
        self.owner = weakref.ref(owner)
        self.worker = worker
        self.thread = QThread()
        self.active = True
        self.callbacks = dict(result=result, error=error, progress=progress, update=update)
        worker.moveToThread(self.thread)
        self.thread.started.connect(worker.run)
        worker.finished.connect(self._result)
        worker.finished.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)
        if hasattr(worker, "error"):
            worker.error.connect(self._error)
            worker.error.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)
        if hasattr(worker, "progress"):
            worker.progress.connect(self._progress)
        if hasattr(worker, "update"):
            worker.update.connect(self._update)
        self.thread.finished.connect(worker.deleteLater)
        self.thread.finished.connect(self._release)
        owner.destroyed.connect(self.cancel)
        _live_tasks.add(self)
        self.thread.start()

    def _deliver(self, kind, *args):
        owner = self.owner()
        callback = self.callbacks.get(kind)
        if self.active and owner is not None and not sip.isdeleted(owner) and callback:
            callback(*args)

    def _result(self, *args):
        self._deliver("result", *args)

    def _error(self, *args):
        self._deliver("error", *args)

    def _progress(self, *args):
        self._deliver("progress", *args)

    def _update(self, *args):
        self._deliver("update", *args)

    def cancel(self, *_):
        self.active = False
        self.callbacks.clear()
        if self.worker is not None and not sip.isdeleted(self.worker) and hasattr(self.worker, "cancel"):
            self.worker.cancel()
        if not sip.isdeleted(self.thread):
            self.thread.requestInterruption()
            self.thread.quit()

    def _release(self):
        self.active = False
        self.callbacks.clear()
        self.worker = None
        self.thread.deleteLater()
        _live_tasks.discard(self)
        self.deleteLater()
