from __future__ import annotations

from laitoxx.features.osint.contact_lookup.phone_metadata import describe_phone
from laitoxx.features.osint.contact_lookup.service import lookup_contacts
from laitoxx.features.osint.username_osint.checker import UsernameChecker
from laitoxx.features.osint.username_osint.site_db import SiteDB
from laitoxx.features.utilities.ioc_extractor import extract_entities
from laitoxx.shared import identifiers as ident

from .model import Cancelled, Found, TransformResult


def split_email(address: str, _cancelled: Cancelled) -> TransformResult:
    local, domain = address.rsplit("@", 1)
    return TransformResult([
        Found(domain, "Website", "mail domain", "MemberOf"),
        # I drop the tag after a plus sign, because it is not a part of the mailbox name.
        Found(local.partition("+")[0], "Username", "possible username", description="Part of the address, unverified"),
    ])


def _accounts(report: dict, relation: str) -> list[Found]:
    items = []
    for row in report["results"]:
        if row["status"] != "found":
            continue
        for profile in row["profiles"] or [{}]:
            url = str(profile.get("url") or row["final_url"] or row["url"])
            items.append(Found(
                row["source"], "SocialAccount", relation, "RegisteredOn", "\n".join(row["information"])[:1000],
                {"url": url, "username": ident.profile_handle(url), "name": str(profile.get("name") or "")},
            ))
    return items


def email_sources(address: str, cancelled: Cancelled) -> TransformResult:
    return TransformResult(_accounts(lookup_contacts(address, "email", cancelled=cancelled), "mentioned in"))


def email_registrations(address: str, cancelled: Cancelled) -> TransformResult:
    report = lookup_contacts(address, "email", source_ids=(), registration=True, cancelled=cancelled)
    return TransformResult(_accounts(report, "registered on"))


def phone_sources(number: str, cancelled: Cancelled) -> TransformResult:
    return TransformResult(_accounts(lookup_contacts(number, "phone", cancelled=cancelled), "mentioned in"))


def phone_registrations(number: str, cancelled: Cancelled) -> TransformResult:
    report = lookup_contacts(number, "phone", source_ids=(), registration=True, cancelled=cancelled)
    return TransformResult(_accounts(report, "registered on"))


def phone_plan(number: str, _cancelled: Cancelled) -> TransformResult:
    data = describe_phone(number)
    place = ", ".join(part for part in (data["area_en"], data["country_en"]) if part)
    items = [Found(place, "Address", "numbering plan", "LocatedAt", "Region of the number, not of its owner")] if place else []
    if data["carrier"]:
        items.append(Found(data["carrier"], "Company", "original operator"))
    return TransformResult(items, {"number_type": data["number_type"], "valid_number": str(data["valid"])})


def public_accounts(username: str, cancelled: Cancelled) -> TransformResult:
    # I ask only services with a public API: their answers are exact and come within seconds.
    catalog = SiteDB()
    catalog.load()
    sites = [site for site in catalog.sites if site.engine == "public_api"]
    items = []
    for result in UsernameChecker(sites).check_username(username) if not cancelled() else ():
        if not result.is_found:
            continue
        metadata = {
            "url": result.url, "profile_url": result.profile_url or "", "username": result.observed_username or username,
            "account_id": result.account_id, "name": result.display_name, "identity_status": "unresolved",
            "profile_links": "; ".join(result.profile_links), **result.profile_facts,
        }
        items.append(Found(result.site_name, "SocialAccount", "same username", "RegisteredOn", result.bio, metadata))
    return TransformResult(items)


def published_links(text: str, _cancelled: Cancelled) -> TransformResult:
    links = [link for link in map(ident.web_url, text.split("; ")) if link]
    return TransformResult([Found(link, "URL", "public profile link") for link in links])


def mentioned_entities(text: str, _cancelled: Cancelled) -> TransformResult:
    return TransformResult([Found(item.value, item.graph_type, "mentioned in the description") for item in extract_entities(text)[:300]])
