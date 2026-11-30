from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import networkx


class LazyModule:
    def __init__(self, name: str):
        self._name = name
        self._module = None

    def _load(self) -> networkx:
        if self._module is None:
            self._module = importlib.import_module(self._name)
        return self._module

    def __getattr__(self, attribute):
        return getattr(self._load(), attribute)


nx = LazyModule("networkx")
