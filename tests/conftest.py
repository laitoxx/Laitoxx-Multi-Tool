from __future__ import annotations

import os
import re
import tempfile

import pytest

# I redirect runtime storage before any laitoxx import so tests never touch the user's data directory.
os.environ.setdefault("LAITOXX_DATA_DIR", tempfile.mkdtemp(prefix="laitoxx-tests-"))

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


@pytest.fixture
def console(capsys):
    def read() -> str:
        return _ANSI.sub("", capsys.readouterr().out)

    return read
