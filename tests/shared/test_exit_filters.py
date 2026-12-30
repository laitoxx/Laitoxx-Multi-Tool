from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# I register the probe before the filters: exit handlers run in reverse order, so it sees the state PyQt cleans up.
PROBE = """
import atexit
import os

from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication, QWidget

from laitoxx.app.idle_warmup import IdleWarmup
from laitoxx.interfaces.gui.window_sizing import WindowSizer

app = QApplication([])
widget = QWidget()
calls = []


def probe():
    calls.clear()
    app.sendEvent(widget, QEvent(QEvent.Type.User))
    os._exit(3 if calls else 0)


def record(self, watched, event):
    calls.append(event.type())
    return False


atexit.register(probe)
WindowSizer.eventFilter = record
IdleWarmup.eventFilter = record
"""

INSTALL = {
    "window_sizer": "keep = WindowSizer(app)",
    "idle_warmup": "keep = IdleWarmup(app, []); keep.start()",
}
CHECK_ACTIVE = """
app.sendEvent(widget, QEvent(QEvent.Type.User))
if not calls:
    os._exit(4)
"""


@pytest.mark.parametrize("name", INSTALL)
def test_application_filters_are_detached_before_qt_teardown(name, tmp_path):
    environment = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "src"),
        "QT_QPA_PLATFORM": "offscreen",
        "LAITOXX_DATA_DIR": str(tmp_path),
    }
    result = subprocess.run(
        [sys.executable, "-c", f"{PROBE}\n{INSTALL[name]}\n{CHECK_ACTIVE}"],
        cwd=ROOT, env=environment, capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stderr
