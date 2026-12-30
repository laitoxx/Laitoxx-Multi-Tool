from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import laitoxx
from laitoxx.shared.secret_channel import receive_secret

HEAD = "from laitoxx.shared.secret_channel import read_channel, send_secret\nchannel = read_channel()\n"


def _ask(code, timeout=30):
    environment = {**os.environ, "PYTHONPATH": str(Path(laitoxx.__file__).resolve().parents[1])}
    return receive_secret([sys.executable, "-c", HEAD + code], environment, timeout)


def test_the_secret_arrives_unchanged():
    assert _ask("send_secret(channel, ' p\\u00e4ss \\u043f\\u0430\\u0440\\nend ')") == " p\u00e4ss \u043f\u0430\u0440\nend "


def test_a_closed_window_gives_nothing():
    assert _ask("raise SystemExit(1)") == ""


def test_a_wrong_key_is_ignored():
    assert _ask("send_secret((channel[0], 'wrong'), 'fake')\nsend_secret(channel, 'real')") == "real"


def test_a_silent_window_is_stopped():
    started = time.monotonic()
    assert _ask("import time\ntime.sleep(60)", timeout=1) == ""
    assert time.monotonic() - started < 20
