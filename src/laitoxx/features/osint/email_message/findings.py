from __future__ import annotations

import re
from datetime import datetime

from .authentication import aligned, results_of
from .brands import claimed, imitated
from .parser import domain_of

SEVERITIES = ("high", "medium", "low", "info")
_ADDRESS = re.compile(r"[\w.+-]+@(?:[\w-]+\.)+[\w-]{2,}")

# I keep the English wording here for reports; the interface uses the matching translation keys.
MESSAGES = {
    "dmarc_fail": ("The sender domain {subject} is not confirmed", "The real owner of the domain probably did not send this letter."),
    "spf_fail": ("The sending server is not allowed for {subject}", "This happens with forged senders and with forwarded letters."),
    "dkim_fail": ("The signature of {subject} did not pass", "The letter was changed on the way or the signature is forged."),
    "dkim_invalid": ("The signature of {subject} does not match its key", "The letter was changed on the way or the signature is forged."),
    "body_changed": ("The text was changed after signing by {subject}", "Mailing lists and antivirus software also do this."),
    "dkim_partial": ("The signature of {subject} covers only a part of the text", "Anyone could add content below the signed part."),
    "no_auth": ("There are no sender checks in the letter", "Save the letter as a file from the mailbox that received it."),
    "auth_unconfirmed": ("The check results come from an unknown server: {subject}", "The sender could have written these results."),
    "dmarc_none": ("{subject} does not ask to block forged letters", "Its DMARC policy is absent or only collects statistics."),
    "name_address": ("The sender name shows another address: {subject}", "Trust the real address, not the name next to it."),
    "reply_other": ("Replies go to another domain: {subject}", "Check that this address belongs to the same organization."),
    "return_other": ("Delivery errors go to another domain: {subject}", "This is normal for mailing services."),
    "many_senders": ("The letter has several sender lines", "Mail programs may show different senders for it."),
    "sender_punycode": ("The sender domain uses special letters: {subject}", "Such letters may imitate a well-known name."),
    "name_brand": ("The sender calls itself {brand}, but writes from {subject}", "Check on the official website whether it uses this domain."),
    "sender_lookalike": ("The sender domain imitates {brand}: {subject}", "Letters in the name are replaced or doubled. Do not trust this letter."),
    "sender_brand": ("The sender domain only mentions {brand}: {subject}", "Anyone can register such a name. Check the official website."),
    "time_backwards": ("Server times go backwards by {minutes} min", "One of the lines may be forged, or a server clock is wrong."),
    "date_shifted": ("The letter date differs from delivery by {hours} h", "The date is set by the sender and can be anything."),
    "no_route": ("There are no server lines", "The path cannot be restored from this copy."),
    "plain_hop": ("The letter reached {subject} without encryption", "Its text could be read on the way."),
    "link_mismatch": ("The link text shows one site, the link opens {subject}", "Mailing services do this to count clicks, and so do scammers."),
    "link_script": ("A link runs code instead of opening a site", "Do not click links in this letter."),
    "link_ip_host": ("A link opens an address without a site name: {subject}", "Ordinary sites do not do this."),
    "link_punycode": ("The link domain uses special letters: {subject}", "Such letters may imitate a well-known name."),
    "link_shortener": ("A short link hides the real address: {subject}", "Find out where it leads before opening it."),
    "link_userinfo": ("A link hides its site behind an @ sign: {subject}", "The text before @ is not the site."),
    "link_lookalike": ("The link domain imitates {brand}: {subject}", "Letters in the name are replaced or doubled. Do not open the link."),
    "link_brand": ("The link domain only mentions {brand}: {subject}", "Anyone can register such a name. Open the official website yourself."),
    "form": ("The letter contains an input form", "Do not type passwords or card details in a letter."),
    "tracking": ("Hidden pictures report that the letter was opened: {count}", "Turn off remote pictures in the mail program."),
    "file_program": ("The attachment can run code: {subject}", "Do not open it."),
    "file_double_extension": ("The attachment pretends to be a document: {subject}", "Do not open it."),
    "file_hidden_direction": ("The attachment hides its real extension: {subject}", "Do not open it."),
    "file_disguised": ("The attachment is a program with another extension: {subject}", "Do not open it."),
    "file_program_inside": ("The archive contains a program: {subject}", "Do not run files from it."),
    "file_encrypted": ("The archive has a password: {subject}", "Antivirus software cannot check it."),
    "file_macros": ("The document contains macros: {subject}", "Do not allow macros to run."),
    "file_page": ("The attachment is a web page: {subject}", "Such pages often imitate sign-in forms."),
}
_LINK_LEVELS = {"script": "high", "userinfo": "high", "mismatch": "medium", "ip_host": "medium", "punycode": "medium", "shortener": "low",
                "lookalike": "high", "brand": "medium"}
_FILE_LEVELS = {
    "program": "high", "double_extension": "high", "hidden_direction": "high", "disguised": "high", "program_inside": "high",
    "encrypted": "medium", "macros": "medium", "page": "medium",
}


def finding(code: str, severity: str, subject: str = "", **values) -> dict:
    return {"code": code, "severity": severity, "subject": subject, "values": values}


def describe(item: dict) -> tuple[str, str]:
    title, advice = MESSAGES[item["code"]]
    return title.format(subject=item["subject"], **item["values"]), advice


def _sender(report: dict) -> list[dict]:
    items, sender = [], report["sender"]
    address, domain = sender["address"].casefold(), sender["domain"]
    if report["sender_lines"] > 1:
        items.append(finding("many_senders", "high"))
    shown = next((value for value in _ADDRESS.findall(sender["name"]) if value.casefold() != address), "")
    if shown:
        items.append(finding("name_address", "low" if aligned(domain_of(shown), domain) else "high", shown))
    if any(label.startswith("xn--") for label in domain.split(".")) or not domain.isascii():
        items.append(finding("sender_punycode", "medium", domain))
    brand, way = imitated(domain)
    if brand:
        items.append(finding(f"sender_{way}", _LINK_LEVELS[way], domain, brand=brand))
    elif brand := claimed(sender["name"], domain):
        items.append(finding("name_brand", "medium", domain, brand=brand))
    other = next((item["address"] for item in report["reply_to"] if not aligned(domain_of(item["address"]), domain)), "")
    if other and domain:
        items.append(finding("reply_other", "medium", other))
    back = domain_of(report["return_path"])
    if back and domain and not aligned(back, domain):
        items.append(finding("return_other", "info", back))
    return items


def _authentication(report: dict) -> list[dict]:
    auth, items, domain = report["authentication"], [], report["sender"]["domain"]
    if any(item["result"] == "fail" for item in results_of(auth, "dmarc")) and report["sender_state"] != "confirmed":
        items.append(finding("dmarc_fail", "high", domain))
    passed = any(item["result"] == "pass" for item in results_of(auth, "dmarc"))
    for item in results_of(auth, "spf"):
        if item["result"] in {"fail", "softfail"}:
            level = "low" if passed or item["result"] == "softfail" else "medium"
            items.append(finding("spf_fail", level, item["domain"] or domain))
    for item in results_of(auth, "dkim"):
        if item["result"] == "fail":
            items.append(finding("dkim_fail", "low" if passed else "medium", item["domain"] or domain))
    for item in report["signatures"]:
        if item["body"] == "changed":
            items.append(finding("body_changed", "medium", item["domain"]))
        elif item["signature"] == "invalid":
            items.append(finding("dkim_invalid", "medium", item["domain"]))
        if item["partial"]:
            items.append(finding("dkim_partial", "low", item["domain"]))
    if not auth["results"] and report["sender_state"] == "unknown":
        items.append(finding("no_auth", "info"))
    elif auth["server"] and not auth["confirmed"]:
        items.append(finding("auth_unconfirmed", "info", auth["server"]))
    if report["dns_checked"] and report["dmarc_policy"] in {"none", "missing"}:
        items.append(finding("dmarc_none", "info", domain))
    return items


def _route(report: dict) -> list[dict]:
    hops, items = report["route"], []
    if not hops:
        return [finding("no_route", "info")]
    # I allow five minutes, because server clocks are rarely exact.
    backwards = min((hop["delay"] or 0 for hop in hops), default=0)
    if backwards < -300:
        items.append(finding("time_backwards", "low", minutes=-backwards // 60))
    first = next((hop["time"] for hop in hops if hop["time"]), "")
    if first and report["date"]:
        shift = datetime.fromisoformat(report["date"]) - datetime.fromisoformat(first)
        hours = int(abs(shift.total_seconds()) // 3600)
        if hours >= 24:
            items.append(finding("date_shifted", "low", hours=hours))
    plain = next((hop for hop in hops if hop["public"] and "smtp" in hop["protocol"].casefold() and not hop["encrypted"]), None)
    if plain:
        items.append(finding("plain_hop", "info", plain["by"]))
    return items


def evaluate(report: dict) -> list[dict]:
    items = _sender(report) + _authentication(report) + _route(report)
    for link in report["links"]:
        values = {"brand": link["brand"]} if link["brand"] else {}
        items += [finding(f"link_{flag}", _LINK_LEVELS[flag], link["host"], **values) for flag in link["flags"]]
    if report["forms"]:
        items.append(finding("form", "high"))
    if report["tracking"]:
        items.append(finding("tracking", "info", count=report["tracking"]))
    for entry in report["attachments"]:
        items += [finding(f"file_{flag}", _FILE_LEVELS[flag], entry["name"]) for flag in entry["flags"]]
    unique = {(item["code"], item["subject"]): item for item in reversed(items)}
    return sorted(reversed(unique.values()), key=lambda item: SEVERITIES.index(item["severity"]))


def risk_of(items: list[dict]) -> str:
    return next((level for level in ("high", "medium", "low") if any(item["severity"] == level for item in items)), "none")
