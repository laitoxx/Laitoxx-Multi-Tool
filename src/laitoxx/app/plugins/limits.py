from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

FILESYSTEM_MODES = ("none", "read", "write")


class PluginBudgetExceeded(RuntimeError):
    pass


@dataclass(frozen=True)
class PluginPermissions:
    network: bool = True
    hosts: tuple[str, ...] = ()
    local_network: bool = False
    filesystem: str = "write"

    @classmethod
    def from_manifest(cls, value) -> PluginPermissions:
        if value is None:
            return cls()
        if not isinstance(value, dict):
            raise ValueError("permissions must be an object")
        unknown = set(value) - {"network", "local_network", "filesystem"}
        if unknown:
            raise ValueError("Unknown plugin permissions: " + ", ".join(sorted(unknown)))
        network = value.get("network", True)
        hosts: tuple[str, ...] = ()
        if isinstance(network, list):
            if not network or any(not isinstance(item, str) or not item.strip() or "/" in item for item in network):
                raise ValueError("permissions.network lists host names")
            hosts = tuple(sorted({item.strip().lower().rstrip(".") for item in network}))
            network = True
        elif not isinstance(network, bool):
            raise ValueError("permissions.network is a boolean or a host list")
        local_network = value.get("local_network", False)
        if not isinstance(local_network, bool):
            raise ValueError("permissions.local_network must be a boolean")
        filesystem = value.get("filesystem", "write")
        if filesystem not in FILESYSTEM_MODES:
            raise ValueError("permissions.filesystem must be none, read or write")
        return cls(network, hosts, local_network, filesystem)

    def allows_host(self, host: str) -> bool:
        if not self.network:
            return False
        if not self.hosts:
            return True
        host = host.lower().rstrip(".")
        return any(host == item or host.endswith("." + item) for item in self.hosts)

    def describe(self) -> list[str]:
        if not self.network:
            network = "no internet access"
        elif self.hosts:
            network = "use only " + ", ".join(self.hosts)
        else:
            network = "use the internet"
        files = {"none": "no access to files", "read": "read its own files", "write": "read and save its own files"}[self.filesystem]
        rows = [network, files]
        if self.local_network:
            rows.append("reach devices on your local network")
        return rows


@dataclass(frozen=True)
class PluginLimits:
    wall_seconds: float = 600.0
    instructions: int = 2_000_000_000
    memory_bytes: int = 64_000_000
    output_bytes: int = 4_000_000
    http_requests: int = 500
    http_redirects: int = 5
    http_request_body: int = 1_000_000
    http_headers: int = 64
    file_read_bytes: int = 5_000_000
    file_write_bytes: int = 5_000_000
    total_write_bytes: int = 32_000_000
    written_files: int = 256
    cache_entries: int = 2_048
    graphs: int = 32
    graph_nodes: int = 20_000
    value_depth: int = 64
    value_items: int = 200_000
    pattern_subject: int = 4_000_000
    pattern_length: int = 512
    username_workers: int = 30


@dataclass
class RunBudget:
    limits: PluginLimits = field(default_factory=PluginLimits)
    cancel_event: threading.Event | None = None
    started: float = field(default_factory=time.monotonic)
    instructions_used: int = 0
    output_used: int = 0
    output_truncated: bool = False
    http_used: int = 0
    written: dict[str, int] = field(default_factory=dict)
    stopped: str = ""

    @property
    def deadline(self) -> float:
        return self.started + self.limits.wall_seconds

    def remaining(self) -> float:
        return max(0.0, self.deadline - time.monotonic())

    def reason(self) -> str:
        if self.stopped:
            return self.stopped
        if self.cancel_event is not None and self.cancel_event.is_set():
            self.stopped = "Plugin execution was cancelled"
        elif time.monotonic() > self.deadline:
            self.stopped = f"Plugin exceeded the {self.limits.wall_seconds:g} s time limit"
        elif self.instructions_used > self.limits.instructions:
            self.stopped = "Plugin exceeded the instruction limit"
        return self.stopped

    def check(self) -> None:
        reason = self.reason()
        if reason:
            raise PluginBudgetExceeded(reason)

    def tick(self, count: int) -> str:
        self.instructions_used += count
        return self.reason()

    def take_output(self, text: str) -> str | None:
        if self.output_truncated:
            return None
        size = len(text.encode("utf-8", errors="replace"))
        if self.output_used + size <= self.limits.output_bytes:
            self.output_used += size
            return text
        self.output_truncated = True
        return "[sandbox] Plugin output limit reached; further output is discarded."

    def take_request(self) -> None:
        self.check()
        if self.http_used >= self.limits.http_requests:
            raise PluginBudgetExceeded(f"Plugin exceeded {self.limits.http_requests} HTTP requests")
        self.http_used += 1

    def take_write(self, path: str, size: int) -> None:
        self.check()
        if size > self.limits.file_write_bytes:
            raise PluginBudgetExceeded("Plugin file write exceeds the per-file limit")
        if path not in self.written and len(self.written) >= self.limits.written_files:
            raise PluginBudgetExceeded("Plugin exceeded the written file count limit")
        total = sum(self.written.values()) - self.written.get(path, 0) + size
        if total > self.limits.total_write_bytes:
            raise PluginBudgetExceeded("Plugin exceeded the total file write limit")
        self.written[path] = size
