from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from laitoxx.shared.execution import OperationIssue


@dataclass(frozen=True)
class CrawlConfig:


    seed_url: str
    max_pages: int = 200
    max_depth: int = 4
    concurrency: int = 8
    request_delay: float = 0.05
    timeout: float = 10.0
    scope: str = "host"
    query_policy: str = "sort"
    respect_robots: bool = True
    use_sitemap: bool = True
    max_response_bytes: int = 2_000_000
    max_redirects: int = 5
    allowed_content_types: tuple[str, ...] = ("text/html", "application/xhtml+xml")
    analyze_scripts: bool = True
    max_scripts: int = 40
    follow_script_paths: bool = True
    user_agent: str = ""

    def validated(self) -> CrawlConfig:
        if self.scope not in {"host", "subdomains"}:
            raise ValueError("Scope must be host or subdomains")
        if self.query_policy not in {"drop", "sort", "keep"}:
            raise ValueError("Query policy must be drop, sort or keep")
        if not 1 <= self.max_pages <= 10000:
            raise ValueError("Maximum pages must be between 1 and 10000")
        if not 0 <= self.max_depth <= 50:
            raise ValueError("Maximum depth must be between 0 and 50")
        if not 1 <= self.concurrency <= 50:
            raise ValueError("Concurrency must be between 1 and 50")
        if not 1 <= self.timeout <= 120:
            raise ValueError("Timeout must be between 1 and 120 seconds")
        if not self.allowed_content_types:
            raise ValueError("At least one content type must be allowed")
        if not 0 <= self.max_scripts <= 500:
            raise ValueError("Maximum scripts must be between 0 and 500")
        return self


@dataclass
class CrawlForm:


    action: str
    method: str
    fields: list[dict[str, str]] = field(default_factory=list)


@dataclass
class CrawlPage:


    url: str
    depth: int
    parent_url: str = ""
    final_url: str = ""
    status: int | None = None
    title: str = ""
    description: str = ""
    content_type: str = ""
    content_length: int = 0
    response_ms: float = 0.0
    canonical_url: str = ""
    redirect_chain: list[str] = field(default_factory=list)
    internal_links: list[str] = field(default_factory=list)
    external_links: list[str] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)
    forms: list[CrawlForm] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    technologies: list[str] = field(default_factory=list)
    security_headers: dict[str, str] = field(default_factory=dict)
    missing_security_headers: list[str] = field(default_factory=list)
    endpoints: list[str] = field(default_factory=list)
    external_endpoints: list[str] = field(default_factory=list)
    secrets: list[dict[str, str]] = field(default_factory=list)
    comments: list[str] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)
    content_hash: str = ""
    duplicate_of: str = ""
    source: str = "link"
    blocked_by_robots: bool = False
    truncated: bool = False
    error: str = ""

    @property
    def broken(self) -> bool:
        return self.status is not None and self.status >= 400

    @property
    def is_script(self) -> bool:
        return "javascript" in self.content_type or self.url.split("?", 1)[0].endswith((".js", ".mjs"))

    def to_dict(self) -> dict:
        data = asdict(self)
        data["broken"] = self.broken
        return data


@dataclass
class CrawlReport:


    seed_url: str
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    finished_at: str = ""
    pages: list[CrawlPage] = field(default_factory=list)
    issues: list[OperationIssue] = field(default_factory=list)
    cancelled: bool = False
    elapsed_seconds: float = 0.0
    robots_rules: list[str] = field(default_factory=list)
    sitemaps: list[str] = field(default_factory=list)

    def findings(self) -> dict[str, list]:
        def collect(attribute: str) -> list[str]:
            return sorted({value for page in self.pages for value in getattr(page, attribute)})

        secrets: dict[tuple[str, str], dict[str, str]] = {}
        for page in self.pages:
            for secret in page.secrets:
                secrets.setdefault((secret["type"], secret["value"]), {**secret, "url": page.url})
        forms = []
        seen_forms = set()
        for page in self.pages:
            for form in page.forms:
                key = (form.method, form.action, tuple(item.get("name", "") for item in form.fields))
                if key in seen_forms:
                    continue
                seen_forms.add(key)
                fields = ", ".join(item.get("name") or item.get("type", "") for item in form.fields)
                forms.append(f"{form.method} {form.action} [{fields}]")
        return {
            "emails": collect("emails"),
            "phones": collect("phones"),
            "endpoints": collect("endpoints"),
            "external_endpoints": collect("external_endpoints"),
            "secrets": list(secrets.values()),
            "forms": forms,
            "comments": collect("comments"),
            "technologies": collect("technologies"),
            "external_domains": self.external_domains(),
            "robots_rules": list(self.robots_rules),
            "sitemaps": list(self.sitemaps),
            "broken_links": sorted({page.url for page in self.pages if page.broken}),
        }

    def external_domains(self) -> list[str]:
        return sorted(
            {
                link.split("/", 3)[2].casefold()
                for page in self.pages
                for link in page.external_links
                if link.startswith(("http://", "https://"))
            }
        )

    def to_dict(self) -> dict:
        external_domains = self.external_domains()
        return {
            "seed_url": self.seed_url,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "cancelled": self.cancelled,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "summary": {
                "pages": len(self.pages),
                "successful": sum(
                    page.status is not None and page.status < 400 and not page.error for page in self.pages
                ),
                "broken": sum(page.broken for page in self.pages),
                "errors": sum(bool(page.error) for page in self.pages),
                "forms": sum(len(page.forms) for page in self.pages),
                "external_domains": len(external_domains),
                "robots_skipped": sum(page.blocked_by_robots for page in self.pages),
                "duplicates": sum(bool(page.duplicate_of) for page in self.pages),
                "scripts": sum(page.is_script for page in self.pages),
                "secrets": sum(len(page.secrets) for page in self.pages),
            },
            "external_domains": external_domains,
            "findings": self.findings(),
            "pages": [page.to_dict() for page in self.pages],
            "issues": [issue.to_dict() for issue in self.issues],
        }
