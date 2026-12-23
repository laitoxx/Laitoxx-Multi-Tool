from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TokenActivation:


    method: str = ""
    marks: list[str] = field(default_factory=list)
    url: str = ""
    src: str = ""
    dst: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> TokenActivation:
        if not d:
            return cls()
        return cls(
            method=d.get("method", ""),
            marks=d.get("marks", []),
            url=d.get("url", ""),
            src=d.get("src", ""),
            dst=d.get("dst", ""),
        )


@dataclass
class SiteEntry:


    name: str
    url_template: str
    category: str
    check_type: str = "status_code"
    valid_status: list[int] = field(default_factory=lambda: [200])
    invalid_indicators: list[str] = field(default_factory=list)
    avatar_url: str | None = None
    tags: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    request_method: str = "GET"
    timeout: int = 10
    follow_redirects: bool = True
    redirect_detection: bool = False

    presense_strs: list[str] = field(default_factory=list)
    absence_strs: list[str] = field(default_factory=list)
    url_probe: str | None = None
    regex_check: str | None = None
    engine: str | None = None
    url_main: str | None = None
    disabled: bool = False
    activation: TokenActivation | None = None
    errors: dict[str, str] = field(default_factory=dict)
    confidence_threshold: float = 0.0

    @classmethod
    def from_dict(cls, name: str, d: dict) -> SiteEntry:
        activation_data = d.get("activation")
        return cls(
            name=name,
            url_template=d.get("url", ""),
            category=d.get("category", "other"),
            check_type=d.get("check_type", d.get("checkType", "status_code")),
            valid_status=d.get("valid_status", [200]),
            invalid_indicators=d.get("invalid_indicators", []),
            avatar_url=d.get("avatar_url"),
            tags=d.get("tags", []),
            headers=d.get("headers", {}),
            request_method=d.get("request_method", "GET"),
            timeout=d.get("timeout", 10),
            follow_redirects=d.get("follow_redirects", True),
            redirect_detection=d.get("redirect_detection", False),
            presense_strs=d.get("presense_strs", d.get("presenseStrs", [])),
            absence_strs=d.get("absence_strs", d.get("absenceStrs", [])),
            url_probe=d.get("url_probe", d.get("urlProbe")),
            regex_check=d.get("regex_check", d.get("regexCheck")),
            engine=d.get("engine"),
            url_main=d.get("url_main", d.get("urlMain")),
            disabled=d.get("disabled", False),
            activation=TokenActivation.from_dict(activation_data) if activation_data else None,
            errors=d.get("errors", {}),
            confidence_threshold=d.get("confidence_threshold", 0.0),
        )


@dataclass
class CheckResult:


    site_name: str
    url: str
    status: str = "not_found"
    http_code: int | None = None
    response_time_ms: float = 0.0
    avatar_url: str | None = None
    category: str = "other"
    error_message: str | None = None
    confidence: float = 0.0
    retry_count: int = 0
    waf_detected: bool = False
    profile_url: str | None = None
    engine: str | None = None
    evidence: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    observed_username: str = ""
    account_id: str = ""
    display_name: str = ""
    bio: str = ""
    profile_links: list[str] = field(default_factory=list)
    profile_evidence: list[str] = field(default_factory=list)
    identity_avatar_url: str = ""
    profile_facts: dict[str, str] = field(default_factory=dict)

    @property
    def is_found(self) -> bool:
        return self.status in {"confirmed", "probable"}

    @property
    def confidence_pct(self) -> int:
        return int(self.confidence * 100)


SITE_CATEGORIES = [
    "social",
    "development",
    "gaming",
    "dating",
    "professional",
    "music",
    "video",
    "forums",
    "blogging",
    "crypto",
    "shopping",
    "adult",
    "media",
    "art",
    "education",
    "finance",
    "government",
    "messaging",
    "other",
]

CATEGORY_ICONS = {
    "social": "user",
    "development": "code",
    "gaming": "play",
    "dating": "heart",
    "professional": "briefcase",
    "music": "music",
    "video": "image",
    "forums": "message",
    "blogging": "edit",
    "crypto": "wallet",
    "shopping": "wallet",
    "adult": "shield",
    "media": "image",
    "art": "palette",
    "education": "code",
    "finance": "wallet",
    "government": "briefcase",
    "messaging": "message",
    "other": "globe",
}
