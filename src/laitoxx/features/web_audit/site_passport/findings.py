from __future__ import annotations

import re

from ..domain_intelligence import _INTERCEPTION_MARKERS

SEVERITIES = ("critical", "high", "medium", "low", "info")
_WEIGHTS = {"critical": 45, "high": 25, "medium": 10, "low": 4, "info": 0}
# I cap the score so one serious weakness cannot be hidden by otherwise good settings.
_CAPS = {"critical": 39, "high": 74}
_GRADES = ((90, "A"), (75, "B"), (60, "C"), (40, "D"), (0, "F"))
_MIN_HSTS_AGE = 15_552_000
_SESSION_COOKIE = re.compile(r"sess|sid$|auth|token|jwt|login", re.I)
_CSRF_COOKIE = re.compile(r"csrf|xsrf", re.I)

SECURITY_HEADERS = (
    "strict-transport-security", "content-security-policy", "x-frame-options", "x-content-type-options",
    "referrer-policy", "permissions-policy", "cross-origin-opener-policy",
)

# I keep the English wording here for reports; the interface uses the matching translation keys.
MESSAGES = {
    "no_https": ("The site opens over plain HTTP", "Enable HTTPS and redirect every address to it."),
    "no_https_redirect": ("HTTP does not redirect to HTTPS", "Return a permanent redirect from HTTP to HTTPS."),
    "tls_untrusted": ("The certificate is not trusted", "Install a valid certificate with its full chain."),
    "tls_expiring": ("The certificate expires in {days} days", "Renew the certificate and check automatic renewal."),
    "tls_intercepted": (
        "The connection is inspected by local software", "Certificate details describe that software, not the site.",
    ),
    "server_error": ("The site answered with error {status}", "The page may be incomplete, repeat the check later."),
    "hsts_missing": ("HSTS is not set", "Send Strict-Transport-Security with max-age of at least 180 days."),
    "hsts_short": ("HSTS lifetime is too short", "Raise max-age to at least 15552000 seconds."),
    "csp_missing": ("Content-Security-Policy is not set", "Start with a report-only policy, then enforce it."),
    "csp_unsafe": ("Content-Security-Policy allows any inline script", "Replace unsafe-inline with nonces or hashes."),
    "framing_allowed": ("Other sites can embed the page in a frame", "Set frame-ancestors or X-Frame-Options."),
    "nosniff_missing": ("Browsers may guess file types", "Send X-Content-Type-Options: nosniff."),
    "referrer_policy_missing": ("Referrer-Policy is not set", "Use strict-origin-when-cross-origin or stricter."),
    "permissions_policy_missing": ("Permissions-Policy is not set", "Disable browser features the site does not use."),
    "version_disclosed": ("Software version is visible: {subject}", "Hide version numbers in response headers."),
    "cookie_insecure": ("Cookie {subject} can travel without encryption", "Add the Secure flag."),
    "cookie_readable": ("Scripts can read the session cookie {subject}", "Add the HttpOnly flag."),
    "mixed_active": ("Scripts, styles or forms use plain HTTP: {count}", "Load and submit everything over HTTPS."),
    "mixed_passive": ("Images or media use plain HTTP: {count}", "Load media over HTTPS."),
    "file_exposed": ("A private file is public: /{subject}", "Close access to the file and replace any secrets in it."),
    "cors_credentials": (
        "Any site can read signed-in user data", "Allow only trusted origins when credentials are enabled.",
    ),
    "cors_null": ("Access is allowed for the null origin", "Remove null from the allowed origins."),
    "cors_reflected": ("Any site can read responses", "Return Access-Control-Allow-Origin only for trusted origins."),
    "cors_wildcard": ("Responses are readable by any site", "This is normal for public data only."),
    "open_redirect": ("Parameter {subject} redirects to any site", "Allow redirects only to addresses of this site."),
    "security_txt_missing": ("security.txt is missing", "Publish a contact for vulnerability reports."),
}


def finding(code: str, severity: str, area: str, subject: str = "", **values) -> dict:
    return {"code": code, "severity": severity, "area": area, "subject": subject, "values": values}


def describe(item: dict) -> tuple[str, str]:
    title, advice = MESSAGES[item["code"]]
    return title.format(subject=item.get("subject", ""), **item.get("values", {})), advice


def parse_cookie(line: str) -> dict:
    name, *attributes = line.split(";")
    options = {}
    for attribute in attributes:
        key, _, value = attribute.partition("=")
        options[key.strip().casefold()] = value.strip()
    return {
        "name": name.partition("=")[0].strip()[:80],
        "secure": "secure" in options,
        "http_only": "httponly" in options,
        "same_site": options.get("samesite", ""),
    }


def _directives(policy: str) -> dict[str, str]:
    result = {}
    for part in policy.split(";"):
        name, _, value = part.strip().partition(" ")
        if name:
            result.setdefault(name.casefold(), value.casefold())
    return result


def _header_findings(headers: dict, https: bool) -> list[dict]:
    items = []
    if https:
        hsts = headers.get("strict-transport-security", "")
        age = re.search(r"max-age\s*=\s*\"?(\d{1,12})", hsts, re.I)
        if not age or not int(age.group(1)):
            items.append(finding("hsts_missing", "medium", "response"))
        elif int(age.group(1)) < _MIN_HSTS_AGE:
            items.append(finding("hsts_short", "low", "response"))
    policy = _directives(headers.get("content-security-policy", ""))
    if not policy:
        items.append(finding("csp_missing", "medium", "response"))
    else:
        scripts = policy.get("script-src", policy.get("default-src", "'unsafe-inline'"))
        if "'unsafe-inline'" in scripts and "'nonce-" not in scripts and "'sha" not in scripts:
            items.append(finding("csp_unsafe", "low", "response"))
    if "frame-ancestors" not in policy and "x-frame-options" not in headers:
        items.append(finding("framing_allowed", "low", "response"))
    if headers.get("x-content-type-options", "").strip().casefold() != "nosniff":
        items.append(finding("nosniff_missing", "low", "response"))
    if "referrer-policy" not in headers:
        items.append(finding("referrer_policy_missing", "info", "response"))
    if "permissions-policy" not in headers:
        items.append(finding("permissions_policy_missing", "info", "response"))
    for name in ("server", "x-powered-by", "x-aspnet-version"):
        if re.search(r"\d+\.\d+", headers.get(name, "")):
            items.append(finding("version_disclosed", "low", "response", headers[name][:80]))
    return items


def _cookie_findings(cookies: list[dict], https: bool) -> list[dict]:
    items = []
    for cookie in cookies:
        name = cookie["name"]
        sensitive = bool(_SESSION_COOKIE.search(name)) and not _CSRF_COOKIE.search(name)
        if https and not cookie["secure"]:
            items.append(finding("cookie_insecure", "medium" if sensitive else "low", "response", name))
        if sensitive and not cookie["http_only"]:
            items.append(finding("cookie_readable", "medium", "response", name))
    return items


def _tls_findings(passport: dict) -> list[dict]:
    if passport["untrusted_certificate"]:
        return [finding("tls_untrusted", "critical", "tls")]
    tls, items = passport["tls"], []
    days = tls.get("days_left")
    if isinstance(days, int) and days < 21:
        items.append(finding("tls_expiring", "high" if days < 7 else "medium", "tls", days=days))
    issuer = " ".join(str(value) for value in (tls.get("issuer") or {}).values()).casefold()
    if any(marker in issuer for marker in _INTERCEPTION_MARKERS):
        items.append(finding("tls_intercepted", "info", "tls"))
    return items


def _cors_findings(issues: list[dict]) -> list[dict]:
    items = []
    if any(issue["credentials"] for issue in issues):
        items.append(finding("cors_credentials", "high", "cors"))
    kinds = {issue["kind"] for issue in issues if not issue["credentials"]}
    for kind, severity in (("null", "medium"), ("reflected", "low"), ("wildcard", "info")):
        if kind in kinds:
            items.append(finding(f"cors_{kind}", severity, "cors"))
    return items


def evaluate(passport: dict) -> list[dict]:
    response = passport["response"]
    items = _tls_findings(passport)
    if response:
        https = response["final_url"].startswith("https://")
        if not https:
            items.append(finding("no_https", "high", "response"))
        elif passport["https_upgrade"].get("upgraded") is False:
            items.append(finding("no_https_redirect", "medium", "upgrade"))
        if response["status"] >= 500:
            items.append(finding("server_error", "info", "response", status=response["status"]))
        items += _header_findings(response["headers"], https)
        items += _cookie_findings(passport["cookies"], https)
        if https and response["mixed_active"]:
            items.append(finding("mixed_active", "medium", "response", count=len(response["mixed_active"])))
        if https and response["mixed_passive"]:
            items.append(finding("mixed_passive", "low", "response", count=len(response["mixed_passive"])))
    items += [finding("file_exposed", entry["severity"], "files", entry["path"]) for entry in passport["exposed_files"]]
    items += _cors_findings(passport["cors"])
    items += [finding("open_redirect", "medium", "redirects", name) for name in passport["open_redirects"]]
    if passport["public_files"] and not passport["public_files"]["security_txt"]:
        items.append(finding("security_txt_missing", "info", "public"))
    return sorted(items, key=lambda item: SEVERITIES.index(item["severity"]))


def rate(items: list[dict]) -> tuple[int, str]:
    # I count repeated findings once per severity step so a page with many cookies is not scored as a disaster.
    score, seen = 100, set()
    for item in items:
        if (item["code"], item["severity"]) not in seen:
            seen.add((item["code"], item["severity"]))
            score -= _WEIGHTS[item["severity"]]
        score = min(score, _CAPS.get(item["severity"], 100))
    score = max(0, score)
    return score, next(grade for limit, grade in _GRADES if score >= limit)
