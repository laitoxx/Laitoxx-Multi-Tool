from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Literal

Status = Literal["found", "no_data", "unchecked"]


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    kind: str
    template: str
    parser: str = "html"
    scope: str = "global"


@dataclass
class LookupResult:
    source_id: str
    source: str
    query: str
    url: str
    status: Status = "unchecked"
    reason: str = "unrecognized_response"
    http_status: int | None = None
    final_url: str = ""
    information: list[str] = field(default_factory=list)
    profiles: list[dict] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    checked_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Page:
    url: str
    status: int
    text: str
    content_type: str = "text/html"


class LookupCancelled(Exception):
    pass
