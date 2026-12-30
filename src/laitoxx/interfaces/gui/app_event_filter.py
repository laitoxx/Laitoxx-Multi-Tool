from __future__ import annotations

import atexit
import contextlib

from PyQt6.QtCore import QCoreApplication, QObject


def install_app_filter(app: QCoreApplication, event_filter: QObject) -> None:
    app.installEventFilter(event_filter)
    # I detach the filter before PyQt destroys the application at exit.
    # I avoid an access violation this way: a Python filter cannot receive the Destroy event of a partly destroyed widget.
    atexit.register(remove_app_filter, app, event_filter)


def remove_app_filter(app: QCoreApplication, event_filter: QObject) -> None:
    # I accept wrappers whose Qt object is already deleted, because nothing is left to detach.
    with contextlib.suppress(RuntimeError):
        app.removeEventFilter(event_filter)
