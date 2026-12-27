from __future__ import annotations

import re
from collections.abc import Callable
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests

from .exposure import SENSITIVE_PATHS, is_exposed, is_html
from .transport import Client, Reply, origin

# I use a reserved documentation domain so probes never name a host that belongs to anybody.
FOREIGN_ORIGIN = "https://site-passport.example"
_REDIRECT_PARAMETERS = (
    "url", "redirect", "redirect_url", "redirectUrl", "return", "returnUrl", "return_url",
    "next", "goto", "dest", "destination", "target", "redir", "redirect_uri",
    "callback", "continue", "forward", "location", "to", "out", "link",
)
_GROUP_SIZE = 7
_CMS_NAMES = ("WordPress", "Joomla", "Drupal")
Checkpoint = Callable[[], None]


class ProbeError(RuntimeError):
    def __init__(self, message: str, partial: list[dict]) -> None:
        super().__init__(message)
        self.partial = partial


def probe_https_upgrade(client: Client, base: str) -> dict:
    host = urlsplit(base).netloc
    reply = client.get(f"http://{host}/", limit=1)
    target = urljoin(f"http://{host}/", reply.headers.get("location", ""))
    if 300 <= reply.status < 400 and urlsplit(target).scheme == "http":
        reply = client.get(target, limit=1, follow=True)
        target = reply.url
    return {"status": reply.status, "upgraded": urlsplit(target).scheme == "https"}


def probe_cors(client: Client, url: str) -> list[dict]:
    issues = []
    for value in (FOREIGN_ORIGIN, "null"):
        headers = client.get(url, limit=1, headers={"Origin": value}).headers
        allowed = headers.get("access-control-allow-origin", "").strip()
        credentials = headers.get("access-control-allow-credentials", "").strip().casefold() == "true"
        if allowed == "*":
            issues.append({"kind": "wildcard", "credentials": False})
        elif allowed == value:
            issues.append({"kind": "null" if value == "null" else "reflected", "credentials": credentials})
    return [issue for index, issue in enumerate(issues) if issue not in issues[:index]]


def _with_parameters(url: str, names) -> str:
    parts = urlsplit(url)
    query = [(name, value) for name, value in parse_qsl(parts.query, keep_blank_values=True) if name not in names]
    query += [(name, f"{FOREIGN_ORIGIN}/") for name in names]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def _leaves_site(client: Client, url: str) -> bool:
    reply = client.get(url, limit=1)
    # I compare the target host because login pages often repeat the parameter inside a safe local address.
    target = urlsplit(urljoin(url, reply.headers.get("location", "").replace("\\", "/")))
    return 300 <= reply.status < 400 and target.hostname == urlsplit(FOREIGN_ORIGIN).hostname


def probe_open_redirect(client: Client, url: str, checkpoint: Checkpoint) -> list[str]:
    vulnerable = []
    for start in range(0, len(_REDIRECT_PARAMETERS), _GROUP_SIZE):
        checkpoint()
        group = _REDIRECT_PARAMETERS[start : start + _GROUP_SIZE]
        if _leaves_site(client, _with_parameters(url, group)):
            for name in group:
                checkpoint()
                if _leaves_site(client, _with_parameters(url, [name])):
                    vulnerable.append(name)
    return vulnerable


def probe_files(client: Client, base: str, checkpoint: Checkpoint) -> list[dict]:
    exposed, failures = [], 0
    for path, (severity, _pattern) in SENSITIVE_PATHS.items():
        checkpoint()
        try:
            reply = client.get(f"{base}/{path}")
        except requests.exceptions.RequestException:
            failures += 1
            # I stop early because a host that drops several requests in a row is usually blocking the client.
            if failures == 3:
                break
            continue
        if reply.status == 200 and is_exposed(path, reply.body):
            exposed.append({"path": path, "severity": severity})
    if failures:
        raise ProbeError(f"File requests failed: {failures}, the list was not checked completely", exposed)
    return exposed


def _text(client: Client, url: str, pattern: str, limit: int = 65536) -> str:
    reply: Reply = client.get(url, limit=limit, follow=True)
    text = reply.body.decode("utf-8", errors="replace")
    return text if reply.status == 200 and not is_html(text) and re.search(pattern, text, re.I | re.M) else ""


def _disallowed(robots: str) -> list[str]:
    # I name the robots of rules that do not apply to everybody, otherwise a ban for one robot looks like a closed site.
    agents, in_rules, rules = [], False, {}
    for line in robots.splitlines():
        name, _, value = line.partition("#")[0].partition(":")
        name, value = name.strip().casefold(), value.strip()
        if name == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(value)
        elif name in {"allow", "disallow"}:
            in_rules = True
            if name == "disallow" and value:
                rules.setdefault(value, {}).update(dict.fromkeys(agents or ["*"]))
    general = [path for path, names in rules.items() if "*" in names]
    limited = []
    for path, names in rules.items():
        if "*" not in names:
            shown = [*list(names)[:3], *([f"+{len(names) - 3}"] if len(names) > 3 else [])]
            limited.append(f"{path} ({', '.join(shown)})")
    return general + limited


def probe_public_files(client: Client, base: str) -> dict:
    robots = _text(client, f"{base}/robots.txt", r"^[ \t]*(?:user-agent|disallow|allow|sitemap)\s*:")
    security = _text(client, f"{base}/.well-known/security.txt", r"^[ \t]*contact\s*:")
    security = security or _text(client, f"{base}/security.txt", r"^[ \t]*contact\s*:")
    declared = re.findall(r"^[ \t]*sitemap\s*:[ \t]*(\S+)", robots, re.I | re.M)
    address = next((link for link in declared if origin(link) == base), f"{base}/sitemap.xml")
    sitemap = _text(client, address, r"<(?:urlset|sitemapindex)\b", 2_000_000)
    return {
        "robots": bool(robots),
        "disallowed": _disallowed(robots)[:50],
        "security_txt": bool(security),
        "security_contacts": re.findall(r"^[ \t]*contact\s*:[ \t]*(\S+)", security, re.I | re.M)[:5],
        "sitemap": address if sitemap else "",
        "sitemap_urls": len(re.findall(r"<loc>", sitemap, re.I)),
    }


def probe_cms_version(client: Client, base: str, detected: set[str]) -> dict:
    candidates = [name for name in _CMS_NAMES if name in detected]
    if not candidates and not detected:
        candidates = list(_CMS_NAMES)
    for name in candidates:
        for path, pattern in _VERSION_SOURCES[name]:
            reply = client.get(f"{base}/{path}", follow=True)
            match = re.search(pattern, reply.body.decode("utf-8", errors="replace"), re.I)
            if reply.status == 200 and match:
                return {"name": name, "version": match.group(1), "source": f"/{path}"}
    return {}


_VERSION_SOURCES = {
    "WordPress": (
        ("feed/", r"<generator>https?://wordpress\.org/\?v=([\d.]+)"),
        ("readme.html", r"<br\s*/?>\s*Version\s+([\d.]+)"),
    ),
    "Joomla": (("administrator/manifests/files/joomla.xml", r"<name>files_joomla</name>[\s\S]{0,2000}?<version>([\d.]+)"),),
    "Drupal": (("core/CHANGELOG.txt", r"\ADrupal\s+([\d.]+)"), ("CHANGELOG.txt", r"\A\s*Drupal\s+([\d.]+)")),
}
