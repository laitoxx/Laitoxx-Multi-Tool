from __future__ import annotations

import ipaddress
import json
import re
import ssl
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from urllib.parse import quote, urlparse

from laitoxx.core.dns import query_dns
from laitoxx.core.settings.network_manager import NetworkManager, create_connection, get_session
from laitoxx.core.settings.tls import trusted_ssl_context

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$",
    re.I,
)
_DNS_TYPES = ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA")
_SECURITY_HEADERS = (
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "referrer-policy",
    "permissions-policy",
    "cross-origin-opener-policy",
)
_INTERCEPTION_MARKERS = (
    "avast", "avg ", "kaspersky", "eset", "bitdefender", "fortinet", "fortigate", "zscaler", "sophos",
    "mcafee", "norton", "dr.web", "netfilter", "fiddler", "mitmproxy", "charles proxy", "burp", "ssl/tls scanning",
)


def normalize_domain(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        raise ValueError("Enter a domain or URL")
    host = urlparse(raw if "://" in raw else f"//{raw}").hostname or raw
    host = host.rstrip(".").casefold()
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise ValueError("The international domain name is invalid") from error
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("Domain Intelligence expects a domain name, not an IP address")
    if not _DOMAIN_RE.fullmatch(host) or not any(char.isalpha() for char in host.rsplit(".", 1)[-1]):
        raise ValueError(f"Invalid domain: {host}")
    return host


def _dns_profile(domain: str) -> dict:
    records: dict[str, list[str]] = {}
    queries = [(kind, domain, kind) for kind in _DNS_TYPES]
    queries += [("DMARC", f"_dmarc.{domain}", "TXT"), ("MTA-STS", f"_mta-sts.{domain}", "TXT")]
    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="domain-dns") as executor:
        futures = {executor.submit(query_dns, name, kind, 5): label for label, name, kind in queries}
        for future in as_completed(futures):
            values = future.result()
            if values:
                records[futures[future]] = values
    return records


def _vcard_name(entity: dict) -> str:
    vcard = entity.get("vcardArray")
    if not isinstance(vcard, list) or len(vcard) < 2 or not isinstance(vcard[1], list):
        return ""
    for field in vcard[1]:
        if isinstance(field, list) and len(field) >= 4 and field[0] == "fn":
            return str(field[3])
    return ""


def _parse_iso(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _days_since(value: str) -> int | None:
    parsed = _parse_iso(value)
    return (datetime.now(UTC) - parsed).days if parsed else None


def _days_until(value: str) -> int | None:
    parsed = _parse_iso(value)
    return (parsed - datetime.now(UTC)).days if parsed else None


def _rdap_profile(domain: str) -> dict:
    url = f"https://rdap.org/domain/{quote(domain)}"
    headers = {"Accept": "application/rdap+json", "User-Agent": "Laitoxx-Domain-Intelligence/1.0"}
    response = get_session().get(url, timeout=8, headers=headers)
    response.raise_for_status()
    data = response.json()
    registrar = ""
    for item in data.get("entities", []):
        if isinstance(item, dict) and "registrar" in (item.get("roles") or []):
            registrar = _vcard_name(item) or str(item.get("handle") or "")
            break
    events = {
        str(item.get("eventAction", "")): str(item.get("eventDate", ""))
        for item in data.get("events", [])
        if isinstance(item, dict)
    }
    secure_dns = data.get("secureDNS") if isinstance(data.get("secureDNS"), dict) else {}
    return {
        "handle": data.get("handle"),
        "ldh_name": data.get("ldhName"),
        "registrar": registrar,
        "dnssec": bool(secure_dns.get("delegationSigned")),
        "age_days": _days_since(events.get("registration", "")),
        "expires_in_days": _days_until(events.get("expiration", "")),
        "status": data.get("status") or [],
        "port43": data.get("port43"),
        "events": events,
        "nameservers": sorted(
            {
                str(item.get("ldhName", "")).casefold()
                for item in data.get("nameservers", [])
                if isinstance(item, dict) and item.get("ldhName")
            }
        ),
        "entities": [
            {"roles": item.get("roles") or [], "handle": item.get("handle") or "", "name": _vcard_name(item)}
            for item in data.get("entities", [])
            if isinstance(item, dict)
        ][:20],
    }


def _http_profile(domain: str) -> dict:
    def build_result(
        status: int, final_url: str, response_headers, body: bytes, encoding: str = "utf-8", history=()
    ) -> dict:
        text = body.decode(encoding or "utf-8", errors="replace")
        title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
        headers = {key.casefold(): value for key, value in response_headers.items()}
        return {
            "status": status,
            "final_url": final_url,
            "redirects": [f"{item.status_code} {item.url}" for item in history],
            "title": re.sub(r"\s+", " ", title.group(1)).strip()[:300] if title else "",
            "server": headers.get("server", ""),
            "powered_by": headers.get("x-powered-by", ""),
            "content_type": headers.get("content-type", ""),
            "security_headers": {name: headers[name] for name in _SECURITY_HEADERS if name in headers},
            "missing_security_headers": [name for name in _SECURITY_HEADERS if name not in headers],
        }

    last_error = ""
    for scheme in ("https", "http"):
        url = f"{scheme}://{domain}"
        try:
            with get_session().get(
                url,
                timeout=12,
                allow_redirects=True,
                stream=True,
                headers={"User-Agent": "Laitoxx-Domain-Intelligence/1.0"},
            ) as response:
                body = response.raw.read(65_536, decode_content=True)
                return build_result(
                    response.status_code, response.url, response.headers, body, response.encoding, response.history
                )
        except Exception as error:
            last_error = str(error)
            if NetworkManager.is_active():
                continue
    raise RuntimeError(last_error or "No HTTP endpoint responded")


def _tls_profile(domain: str, port: int = 443) -> dict:
    with create_connection((domain, port), timeout=8) as raw:
        with trusted_ssl_context().wrap_socket(raw, server_hostname=domain) as connection:
            certificate, cipher = connection.getpeercert(), connection.cipher()
            not_after = certificate.get("notAfter", "")
            days_left = None
            if not_after:
                try:
                    days_left = int((ssl.cert_time_to_seconds(not_after) - time.time()) // 86400)
                except ValueError:
                    days_left = None
            return {
                "protocol": connection.version(),
                "cipher": cipher[0] if cipher else "",
                "subject": dict(item[0] for item in certificate.get("subject", [])),
                "issuer": dict(item[0] for item in certificate.get("issuer", [])),
                "not_before": certificate.get("notBefore", ""),
                "not_after": not_after,
                "days_left": days_left,
                "serial": certificate.get("serialNumber", ""),
                "san_count": len(certificate.get("subjectAltName", [])),
                "san": [value for _, value in certificate.get("subjectAltName", [])][:100],
            }


def analyze_domain_report(report: dict) -> dict:
    findings: list[dict[str, str]] = []

    def add(level: str, title: str, detail: str = "") -> None:
        findings.append({"level": level, "title": title, "detail": detail})

    dns = report.get("dns") or {}
    http = report.get("http") or {}
    tls = report.get("tls") or {}
    registration = report.get("registration") or {}
    txt = " ".join(dns.get("TXT", [])).casefold()
    dmarc = " ".join(dns.get("DMARC", [])).casefold()
    if dns.get("MX"):
        if "v=spf1" not in txt:
            add("medium", "SPF record missing", "Mail from this domain is easier to spoof.")
        elif "+all" in txt:
            add("high", "SPF allows any sender (+all)")
        if "v=dmarc1" not in dmarc:
            add("medium", "DMARC policy missing")
        elif "p=none" in dmarc:
            add("low", "DMARC policy is monitoring only (p=none)")
    if dns and not dns.get("CAA"):
        add("low", "No CAA record", "Any certificate authority may issue certificates for this domain.")
    if registration and not registration.get("dnssec"):
        add("info", "DNSSEC is not enabled")
    expires = registration.get("expires_in_days")
    if isinstance(expires, int) and expires < 30:
        add("high" if expires < 7 else "medium", f"Domain registration expires in {expires} days")
    age = registration.get("age_days")
    if isinstance(age, int) and age < 90:
        add("medium", f"Recently registered domain ({age} days old)")
    days_left = tls.get("days_left")
    if isinstance(days_left, int):
        if days_left < 0:
            add("high", "TLS certificate has expired")
        elif days_left < 14:
            add("medium", f"TLS certificate expires in {days_left} days")
    issuer_text = " ".join(str(value) for value in (tls.get("issuer") or {}).values()).casefold()
    if any(marker in issuer_text for marker in _INTERCEPTION_MARKERS):
        add(
            "info",
            "TLS connection is intercepted locally",
            "The certificate was issued by local inspection software, so certificate details do not reflect the server.",
        )
    if tls.get("protocol") in {"TLSv1", "TLSv1.1", "SSLv3"}:
        add("high", "Outdated TLS protocol", str(tls.get("protocol")))
    missing = http.get("missing_security_headers") or []
    final_url = str(http.get("final_url", ""))
    if final_url.startswith("http://"):
        add("high", "Site is served over plain HTTP")
    elif "strict-transport-security" in missing and final_url:
        add("medium", "HSTS header missing")
    if "content-security-policy" in missing:
        add("low", "Content-Security-Policy header missing")
    if http.get("powered_by"):
        add("info", "Technology disclosed via X-Powered-By", str(http.get("powered_by")))
    for name, message in (report.get("errors") or {}).items():
        add("info", f"{name.upper()} check failed", str(message)[:200])
    weights = {"high": 25, "medium": 10, "low": 4, "info": 0}
    score = max(0, 100 - sum(weights.get(item["level"], 0) for item in findings))
    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    findings.sort(key=lambda item: order.get(item["level"], 4))
    return {"score": score, "findings": findings}


def collect_domain_intelligence(value: str) -> dict:
    domain = normalize_domain(value)
    report = {
        "domain": domain,
        "collected_at": datetime.now(UTC).isoformat(),
        "dns": {},
        "registration": {},
        "http": {},
        "tls": {},
        "errors": {},
    }
    jobs = {"dns": _dns_profile, "registration": _rdap_profile, "http": _http_profile, "tls": _tls_profile}
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="domain-intel") as executor:
        futures = {executor.submit(function, domain): name for name, function in jobs.items()}
        for future in as_completed(futures):
            name = futures[future]
            try:
                report[name] = future.result()
            except Exception as error:
                report["errors"][name] = str(error)
    report["analysis"] = analyze_domain_report(report)
    return report


def domain_intelligence(value: str | None = None) -> dict:
    report = collect_domain_intelligence(value if value is not None else input())
    print(f"Domain Intelligence: {report['domain']}")
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return report
