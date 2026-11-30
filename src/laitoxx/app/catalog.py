from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from importlib import import_module


@dataclass
class ToolSpec:


    handler: str
    input_type: str | None
    prompt: str | None
    desc: str
    threaded: bool
    disabled: bool = False
    requires: str = ""
    _resolved_handler: Callable | None = field(default=None, init=False, repr=False)

    @property
    def available(self) -> bool:
        if self.requires == "leakosint":
            from laitoxx.features.osint.leakosint.config import is_configured

            return is_configured()
        return True

    @property
    def func(self) -> Callable:

        if self._resolved_handler is None:
            module_name, separator, attribute = self.handler.partition(":")
            if not separator or not module_name or not attribute:
                raise ValueError(f"Invalid tool handler: {self.handler!r}")
            module = import_module(module_name)
            resolved = getattr(module, attribute)
            if not callable(resolved):
                raise TypeError(f"Tool handler is not callable: {self.handler}")
            self._resolved_handler = resolved
        return self._resolved_handler
