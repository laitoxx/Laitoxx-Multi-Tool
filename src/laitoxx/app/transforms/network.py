from __future__ import annotations

import ipaddress
from concurrent.futures import ThreadPoolExecutor

import requests

from laitoxx.core.dns import query_dns
from laitoxx.core.settings.network_manager import get_session
from laitoxx.features.web_audit import domain_intelligence, subdomain_discovery
from laitoxx.shared import identifiers as ident

from .model import Cancelled, Found, TransformError, TransformResult

_TIMEOUT = 12
_SHODAN = "From the Shodan InternetDB database, not checked now"
MAX_ITEMS = 300


def dns_records(host: str, _cancelled: Cancelled) -> TransformResult:
    kinds = (("A", "resolves to"), ("AAAA", "resolves to"), ("CNAME", "alias of"), ("MX", "mail server"), ("NS", "name server"))
    with ThreadPoolExecutor(max_workers=len(kinds), thread_name_prefix="transform-dns") as pool:
        answers = list(pool.map(lambda kind: query_dns(host, kind[0], 8), kinds))
    items = []
    for (kind, relation), values in zip(kinds, answers, strict=True):
        for value in values:
            name = value.split()[-1].rstrip(".") if value.split() else ""
            address = ident.ip_address(name)
            if kind in {"A", "AAAA"} and address:
                items.append(Found(address, "IP", relation, "LocatedAt"))
            elif kind not in {"A", "AAAA"} and "." in name:
                items.append(Found(name.casefold(), "Website", relation))
    return TransformResult(items)


def subdomains(host: str, _cancelled: Cancelled) -> TransformResult:
    config = subdomain_discovery.SubdomainDiscoveryConfig(resolve_dns=False, timeout=30, max_results=MAX_ITEMS)
    report = subdomain_discovery.discover_subdomains(host, config)
    if report.issues and not report.records:
        raise ConnectionError(report.issues[0].message)
    return TransformResult([
        Found(record.hostname, "Website", "subdomain", "Owns", ", ".join(record.sources)) for record in report.records
    ])


def registration(host: str, cancelled: Cancelled) -> TransformResult:
    # I go up one level at a time, because registries answer only for the registered name and not for its hosts.
    labels = host.split(".")
    for start in range(max(1, len(labels) - 1)):
        if cancelled():
            return TransformResult()
        domain = ".".join(labels[start:])
        try:
            profile = domain_intelligence._rdap_profile(domain)
        except requests.exceptions.HTTPError as error:
            if error.response is not None and error.response.status_code in {400, 404}:
                continue
            raise
        events = profile["events"]
        facts = {
            "registered_domain": domain, "registered": events.get("registration", "")[:10],
            "expires": events.get("expiration", "")[:10], "registrar": profile["registrar"],
        }
        items = [Found(name, "Website", "name server") for name in sorted({name.rstrip(".") for name in profile["nameservers"]})]
        if profile["registrar"]:
            items.insert(0, Found(profile["registrar"], "Organization", "registrar"))
        return TransformResult(items, facts)
    return TransformResult()


def certificate(host: str, _cancelled: Cancelled) -> TransformResult:
    profile = domain_intelligence._tls_profile(host)
    names = {name.removeprefix("*.").casefold() for name in profile["san"]}
    issuer = profile["issuer"].get("organizationName") or profile["issuer"].get("commonName") or ""
    # I skip the issuer when an antivirus or a filter replaced the certificate on this computer.
    if any(marker in issuer.casefold() for marker in domain_intelligence._INTERCEPTION_MARKERS):
        issuer = ""
    items = [Found(name, "Website", "same certificate") for name in sorted(names - {host}) if "." in name]
    return TransformResult(items, {"certificate_issuer": issuer, "certificate_expires": profile["not_after"]})


def page_host(url: str, _cancelled: Cancelled) -> TransformResult:
    host = ident.hostname(url)
    kind = "IP" if ident.ip_address(host) else "Website"
    return TransformResult([Found(host, kind, "hosted on", "LocatedAt")] if host else [])


def _json(url: str) -> dict:
    response = get_session().get(url, timeout=_TIMEOUT, headers={"Accept": "application/json"})
    if response.status_code == 404:
        return {}
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, dict) else {}


def _public(address: str) -> str:
    # I keep private addresses on this computer: public services know nothing about them.
    if not ipaddress.ip_address(address).is_global:
        raise TransformError("gt_error_private_ip")
    return address


def reverse_dns(address: str, _cancelled: Cancelled) -> TransformResult:
    names = query_dns(ipaddress.ip_address(_public(address)).reverse_pointer, "PTR")
    return TransformResult([Found(name.rstrip(".").casefold(), "Website", "reverse DNS") for name in names])


def network_owner(address: str, _cancelled: Cancelled) -> TransformResult:
    data = _json(f"https://ipwho.is/{_public(address)}")
    if data.get("success") is False:
        raise ConnectionError(str(data.get("message") or "ipwho.is refused the request")[:200])
    connection = data.get("connection") if isinstance(data.get("connection"), dict) else {}
    items = []
    if number := connection.get("asn"):
        items.append(Found(f"AS{number}", "ASN", "announced by", "MemberOf", str(connection.get("org") or "")))
    if owner := connection.get("isp") or connection.get("org"):
        items.append(Found(str(owner), "Organization", "network owner"))
    place = ", ".join(str(data[key]) for key in ("city", "region", "country") if data.get(key))
    return TransformResult(items, {"location": place, "location_basis": "IP geolocation, approximate" if place else ""})


def open_ports(address: str, _cancelled: Cancelled) -> TransformResult:
    data = _json(f"https://internetdb.shodan.io/{_public(address)}")
    items = [Found(f"{address}:{port}", "Service", "open port", description=_SHODAN) for port in data.get("ports") or []]
    items += [Found(str(name).casefold(), "Website", "host name", description=_SHODAN) for name in data.get("hostnames") or []]
    items += [Found(str(name), "Vulnerability", "possible vulnerability", description="Reported by Shodan InternetDB, unverified")
              for name in data.get("vulns") or []]
    return TransformResult(items[:MAX_ITEMS])
