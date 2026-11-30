from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from laitoxx.shared.execution import JobControl, OperationCancelled, ProgressEvent

from .correlation import correlate
from .cosmetics import scan_cosmetics
from .discord import scan_discord
from .identity import resolve_identity
from .models import MODULES, MinecraftReport
from .network import scan_network
from .pivots import build_pivots
from .profiles import scan_profiles
from .sanctions import scan_sanctions
from .servers import scan_servers
from .stores import scan_stores
from .transport import Transport

Progress = Callable[[ProgressEvent], None]


@dataclass
class MinecraftOptions:
    modules: tuple[str, ...] = MODULES
    linked_accounts: list[str] = field(default_factory=list)
    extra_stores: list[str] = field(default_factory=list)
    litebans_panels: list[str] = field(default_factory=list)
    enrich_servers: int = 25


class MinecraftSearchService:
    def __init__(self, options: MinecraftOptions | None = None, control: JobControl | None = None, progress: Progress | None = None):
        self.options = options or MinecraftOptions()
        self.control = control or JobControl()
        self.progress = progress or (lambda event: None)

    def _step(self, phase: str, completed: int, total: int, message: str) -> None:
        self.control.checkpoint()
        self.progress(ProgressEvent(phase, completed, total, message))

    def _run(self, report: MinecraftReport, name: str, task: Callable[[], object]) -> None:
        if name not in self.options.modules:
            return
        started = time.monotonic()
        try:
            task()
        except OperationCancelled:
            raise
        except Exception as error:
            logging.warning("Minecraft module %s failed", name, exc_info=True)
            report.status(f"{name} module", "error", f"{type(error).__name__}: {error}", int((time.monotonic() - started) * 1000))

    def search(self, query: str) -> MinecraftReport:
        report = MinecraftReport(query=query.strip())
        transport = Transport(self.control)
        steps = ["identity", *[name for name in MODULES if name in self.options.modules and name != "identity"], "correlation"]
        try:
            self._step("identity", 0, len(steps), f"Resolving {query}")
            identity, skin = resolve_identity(transport, report, query)
            report.identity = identity
            aliases = identity.aliases
            plan = {
                "servers": lambda: scan_servers(transport, report, aliases, self.options.enrich_servers),
                "profiles": lambda: scan_profiles(transport, report, identity),
                "cosmetics": lambda: scan_cosmetics(transport, report, identity, skin),
                "sanctions": lambda: scan_sanctions(transport, report, aliases, self.options.litebans_panels),
                "discord": lambda: scan_discord(transport, report, identity, self.options.linked_accounts),
                "network": lambda: scan_network(transport, report),
                "stores": lambda: scan_stores(transport, report, aliases, self.options.extra_stores),
                "pivots": lambda: report.pivots.extend(build_pivots(identity)),
            }
            for index, name in enumerate(steps[1:-1], 1):
                self._step(name, index, len(steps), f"Running {name}")
                self._run(report, name, plan[name])
            self._step("correlation", len(steps) - 1, len(steps), "Correlating evidence")
            report.correlations = correlate(report)
            self.progress(ProgressEvent("done", len(steps), len(steps), "Search complete"))
        except OperationCancelled:
            report.cancelled = True
        finally:
            report.finished_at = datetime.now(UTC).isoformat()
            transport.close()
        return report


def minecraft_search(query: str, **options) -> dict:
    return MinecraftSearchService(MinecraftOptions(**options)).search(query).to_dict()
