from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment

from .models import CrawlForm

_EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,63}\b", re.I)
_EMAIL_EXCLUDED_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")
_SECURITY_HEADERS = (
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "referrer-policy",
    "permissions-policy",
    "cross-origin-opener-policy",
)
_SECRET_PATTERNS = (
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{82})\b")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,72}\b")),
    ("Slack webhook", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]{20,}")),
    ("Discord webhook", re.compile(r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]{20,}")),
    ("Stripe secret key", re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{20,99}\b")),
    ("Stripe publishable key", re.compile(r"\bpk_live_[0-9A-Za-z]{20,99}\b")),
    ("Telegram bot token", re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b")),
    ("SendGrid key", re.compile(r"\bSG\.[\w-]{22}\.[\w-]{43}\b")),
    ("Mailgun key", re.compile(r"\bkey-[0-9a-f]{32}\b")),
    ("Twilio SID", re.compile(r"\bAC[0-9a-f]{32}\b")),
    ("OpenAI key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}\b")),
    ("Private key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY(?: BLOCK)?-----")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("Firebase database", re.compile(r"\b[a-z0-9-]+\.firebaseio\.com\b")),
    ("S3 bucket", re.compile(r"\b[a-z0-9.-]{3,63}\.s3[.-](?:[a-z0-9-]+\.)?amazonaws\.com\b")),
    (
        "Hardcoded credential",
        re.compile(
            r"""(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d|auth)["']?\s*[:=]\s*["']([A-Za-z0-9_\-+/=.]{12,120})["']"""
        ),
    ),
)
_STATIC_SUFFIXES = (
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".bmp", ".avif", ".css", ".woff", ".woff2",
    ".ttf", ".otf", ".eot", ".map", ".mp4", ".webm", ".mp3", ".wav",
)
_JS_STRING_RE = re.compile(
    r"""(["'`])((?:https?:)?//[^"'`\s<>\\]{3,300}|/[A-Za-z0-9_\-~.%@!$&()*+,;=:/?#\[\]]{1,300})\1"""
)
_JS_ROUTE_HINT = re.compile(
    r"^/(?:api|v\d+|graphql|rest|rpc|auth|oauth|login|logout|admin|internal|user|users|account|ajax|ws|socket"
    r"|upload|download|search|config|private|debug)\b",
    re.I,
)


def detect_technologies(headers: dict[str, str], body: str) -> list[str]:


    lower = body[:200000].casefold()
    values = " ".join(headers.values()).casefold()
    detected: set[str] = set()
    markers = (
        ("WordPress", ("wp-content/", "wp-includes/")),
        ("Drupal", ("drupal-settings-json", "sites/default/files")),
        ("Joomla", ("/media/system/js/", 'content="joomla')),
        ("React", ("data-reactroot", "__next_data__", "react-dom")),
        ("Next.js", ("__next_data__", "/_next/static/")),
        ("Nuxt", ("__nuxt__", "/_nuxt/")),
        ("Vue", ("data-v-", "__vue__")),
        ("Angular", ("ng-version", "ng-app")),
        ("Svelte", ("svelte-",)),
        ("Vite", ('type="module" crossorigin src="/assets/',)),
        ("jQuery", ("jquery.min.js", "jquery.js")),
        ("Bootstrap", ("bootstrap.min.css", "bootstrap.min.js")),
        ("Tailwind CSS", ("tailwindcss",)),
        ("Google Analytics", ("googletagmanager.com/gtag", "google-analytics.com")),
        ("Google Tag Manager", ("googletagmanager.com/gtm.js",)),
        ("Yandex Metrica", ("mc.yandex.ru/metrika",)),
        ("Shopify", ("cdn.shopify.com",)),
        ("Bitrix", ("/bitrix/js/", "bx-core")),
        ("Tilda", ("tildacdn.com",)),
        ("Cloudflare", ("cf-ray", "cloudflare")),
    )
    for name, needles in markers:
        if any(needle in lower or needle in values for needle in needles):
            detected.add(name)
    server = headers.get("server", "").strip()
    powered = headers.get("x-powered-by", "").strip()
    known = {name.casefold() for name in detected}
    for value in (server, powered):
        if value and value.casefold() not in known:
            detected.add(value)
            known.add(value.casefold())
    return sorted(detected)


def find_secrets(body: str) -> list[dict[str, str]]:
    found: dict[tuple[str, str], dict[str, str]] = {}
    for kind, pattern in _SECRET_PATTERNS:
        for match in pattern.finditer(body):
            value = match.group(1) if match.groups() else match.group(0)
            if kind == "Hardcoded credential" and (value.isdigit() or len(set(value)) < 6):
                continue
            start = max(0, match.start() - 40)
            context = " ".join(body[start : match.end() + 40].split())
            found.setdefault((kind, value), {"type": kind, "value": value[:160], "context": context[:220]})
            if len(found) >= 50:
                return list(found.values())
    return list(found.values())


def clean_emails(body: str) -> list[str]:
    return sorted(
        {
            email
            for email in _EMAIL_RE.findall(body)
            if not email.casefold().endswith(_EMAIL_EXCLUDED_SUFFIXES) and not re.search(r"@\d+x\.", email)
        }
    )


def extract_script_paths(body: str, base_url: str, limit: int = 400) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for match in _JS_STRING_RE.finditer(body):
        value = match.group(2).strip()
        if value.startswith("//"):
            value = "https:" + value
        lowered = value.casefold().split("?", 1)[0].split("#", 1)[0]
        if lowered.endswith(_STATIC_SUFFIXES) or any(char in value for char in "{}$*<>|^\\ "):
            continue
        if value.startswith("/"):
            segments = [part for part in lowered.split("/") if part]
            if not segments or len(value) < 3 or value.count("/") > 12:
                continue
            if not re.fullmatch(r"[a-z0-9_\-.~%@:]+", segments[0]) or segments[0] in {"..", "."}:
                continue
        absolute = urljoin(base_url, value)
        if absolute not in seen:
            seen.add(absolute)
            found.append(absolute)
        if len(found) >= limit:
            break
    return found


def is_endpoint_like(url: str) -> bool:
    path = "/" + url.split("://", 1)[-1].split("/", 1)[-1] if "://" in url else url
    return bool(_JS_ROUTE_HINT.match(path)) or ".php" in path or ".json" in path or "?" in path


def parse_script(body: str, script_url: str) -> dict:


    return {
        "paths": extract_script_paths(body, script_url),
        "secrets": find_secrets(body),
        "emails": clean_emails(body),
    }


def parse_html(body: str, page_url: str, headers: dict[str, str]) -> dict:


    soup = BeautifulSoup(body, "html.parser")
    title = soup.title.get_text(" ", strip=True)[:300] if soup.title else ""
    description_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    description = str(description_tag.get("content", ""))[:500] if description_tag else ""
    if not description:
        og_tag = soup.find("meta", attrs={"property": re.compile(r"^og:description$", re.I)})
        description = str(og_tag.get("content", ""))[:500] if og_tag else ""
    canonical_tag = soup.find("link", attrs={"rel": lambda value: value and "canonical" in value})
    canonical = urljoin(page_url, canonical_tag.get("href", "")) if canonical_tag else ""
    links: set[str] = set()
    assets: set[str] = set()
    phones: set[str] = set()
    scripts: list[str] = []
    for tag in soup.find_all(("a", "area"), href=True):
        href = str(tag.get("href", "")).strip()
        lowered = href.casefold()
        if lowered.startswith("tel:"):
            phones.add(href[4:].strip())
        elif lowered.startswith(("mailto:", "javascript:", "data:", "#")):
            continue
        else:
            links.add(urljoin(page_url, href))
    for tag, attribute in (("iframe", "src"), ("frame", "src")):
        for item in soup.find_all(tag):
            value = str(item.get(attribute, "")).strip()
            if value and not value.casefold().startswith(("javascript:", "data:", "about:")):
                links.add(urljoin(page_url, value))
    for item in soup.find_all("link", href=True):
        rel = {value.casefold() for value in (item.get("rel") or [])}
        href = urljoin(page_url, str(item.get("href", "")).strip())
        if "modulepreload" in rel:
            if href not in scripts:
                scripts.append(href)
            assets.add(href)
        elif {"alternate", "next", "prev", "author", "help"} & rel:
            links.add(href)
        else:
            assets.add(href)
    for tag in ("script", "img", "source", "video", "audio"):
        for item in soup.find_all(tag):
            value = str(item.get("src", "")).strip()
            if value and not value.casefold().startswith("data:"):
                absolute = urljoin(page_url, value)
                assets.add(absolute)
                if tag == "script" and absolute not in scripts:
                    scripts.append(absolute)
    inline_scripts = "\n".join(item.get_text() for item in soup.find_all("script") if not item.get("src"))
    comments: list[str] = []
    for comment in soup.find_all(string=lambda value: isinstance(value, Comment)):
        text = " ".join(str(comment).split())
        if len(text) >= 4 and not text.casefold().startswith(("[if", "<![endif", "googleoff", "googleon")):
            comments.append(text[:300])
        if len(comments) >= 30:
            break
    forms: list[CrawlForm] = []
    for form in soup.find_all("form"):
        fields = []
        for field in form.find_all(("input", "select", "textarea")):
            fields.append(
                {
                    "name": str(field.get("name", "")),
                    "type": str(field.get("type", field.name)),
                }
            )
        forms.append(
            CrawlForm(
                action=urljoin(page_url, str(form.get("action", "")) or page_url),
                method=str(form.get("method", "GET")).upper(),
                fields=fields,
            )
        )
    normalized_headers = {key.casefold(): value for key, value in headers.items()}
    return {
        "title": title,
        "description": description,
        "canonical_url": canonical,
        "raw_links": sorted(links),
        "assets": sorted(assets),
        "forms": forms,
        "emails": clean_emails(body),
        "phones": sorted(phones),
        "scripts": scripts,
        "comments": comments,
        "secrets": find_secrets(body),
        "script_paths": extract_script_paths(inline_scripts, page_url) if inline_scripts.strip() else [],
        "technologies": detect_technologies(normalized_headers, body),
        "security_headers": {
            name: normalized_headers[name] for name in _SECURITY_HEADERS if name in normalized_headers
        },
        "missing_security_headers": [name for name in _SECURITY_HEADERS if name not in normalized_headers],
    }
