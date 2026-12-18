from __future__ import annotations

import os
import tempfile

# I redirect runtime storage before any laitoxx import so tests never touch the user's data directory.
os.environ.setdefault("LAITOXX_DATA_DIR", tempfile.mkdtemp(prefix="laitoxx-tests-"))
