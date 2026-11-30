from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

MODULES = ("identity", "servers", "profiles", "cosmetics", "sanctions", "discord", "network", "stores", "pivots")


@dataclass
class SourceStatus:
    source: str
    state: str = "ok"
    detail: str = ""
    elapsed_ms: int = 0


@dataclass
class NameChange:
    username: str
    changed_at: str = ""


@dataclass
class SkinRecord:
    texture_hash: str
    url: str = ""
    slim: bool = False
    first_seen: str = ""
    source: str = ""


@dataclass
class Identity:
    username: str
    uuid: str = ""
    premium: bool = False
    offline_uuid: str = ""
    skin_url: str = ""
    cape_url: str = ""
    slim: bool = False
    skin_sha256: str = ""
    history: list[NameChange] = field(default_factory=list)
    skins: list[SkinRecord] = field(default_factory=list)
    created_at: str = ""
    bio: str = ""
    location: str = ""
    socials: dict[str, str] = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)

    @property
    def raw_uuid(self) -> str:
        return self.uuid.replace("-", "")

    @property
    def aliases(self) -> list[str]:
        names = [self.username, *(item.username for item in self.history)]
        return list(dict.fromkeys(name for name in names if name))


@dataclass
class ServerRecord:
    name: str
    address: str = ""
    last_seen: str = ""
    hours_played: float = 0.0
    alias: str = ""
    source: str = "minecraft-statistic.net"
    online: bool | None = None
    motd: str = ""
    version: str = ""
    players_online: int | None = None
    players_max: int | None = None
    player_present: bool = False
    page_url: str = ""


@dataclass
class ProfileHit:
    site: str
    url: str
    category: str = "server"
    fields: dict[str, str] = field(default_factory=dict)


@dataclass
class Cape:
    provider: str
    active: bool
    image: str = ""
    url: str = ""
    detail: str = ""


@dataclass
class Sanction:
    network: str
    kind: str
    reason: str = ""
    staff: str = ""
    date: str = ""
    expires: str = ""
    active: bool | None = None
    url: str = ""


@dataclass
class DiscordLink:
    discord_id: str
    source: str
    username: str = ""
    global_name: str = ""
    created_at: str = ""
    avatar: str = ""
    confidence: str = "medium"


@dataclass
class StorePurchase:
    store: str
    item: str = ""
    amount: str = ""
    date: str = ""
    url: str = ""


@dataclass
class Pivot:
    label: str
    url: str
    kind: str = "search"


@dataclass
class Correlation:
    subject: str
    relation: str
    evidence: str
    confidence: str = "low"


@dataclass
class MinecraftReport:
    query: str
    identity: Identity | None = None
    servers: list[ServerRecord] = field(default_factory=list)
    profiles: list[ProfileHit] = field(default_factory=list)
    capes: list[Cape] = field(default_factory=list)
    renders: dict[str, str] = field(default_factory=dict)
    sanctions: list[Sanction] = field(default_factory=list)
    discord: list[DiscordLink] = field(default_factory=list)
    network: dict[str, Any] = field(default_factory=dict)
    purchases: list[StorePurchase] = field(default_factory=list)
    pivots: list[Pivot] = field(default_factory=list)
    correlations: list[Correlation] = field(default_factory=list)
    sources: list[SourceStatus] = field(default_factory=list)
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    finished_at: str = ""
    cancelled: bool = False

    def status(self, source: str, state: str = "ok", detail: str = "", elapsed_ms: int = 0) -> None:
        self.sources.append(SourceStatus(source, state, detail[:300], elapsed_ms))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.identity is not None:
            data["identity"]["aliases"] = self.identity.aliases
            data["identity"]["raw_uuid"] = self.identity.raw_uuid
        return data
