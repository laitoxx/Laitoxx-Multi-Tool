from __future__ import annotations

import ipaddress
from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from typing import Any

from laitoxx.core.localization.i18n import TRANSLATIONS
from laitoxx.shared.graph.model import NODE_TYPES, Graph, Node

Cancelled = Callable[[], bool]


class CommandError(ValueError):
    pass


@dataclass(frozen=True)
class Parameter:
    name: str
    description: str
    kind: str = "string"
    required: bool = False
    default: Any = None
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class Command:
    name: str
    description: str
    parameters: tuple[Parameter, ...]
    run: Callable[[dict, Cancelled], dict]
    network: bool = True
    report_kind: str = ""
    brief: Callable[[dict], dict] | None = None

    def schema(self) -> dict:
        properties = {}
        for item in self.parameters:
            properties[item.name] = {"type": item.kind, "description": item.description}
            if item.choices:
                properties[item.name]["enum"] = list(item.choices)
            if item.default is not None:
                properties[item.name]["default"] = item.default
        required = [item.name for item in self.parameters if item.required]
        return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}

    def arguments(self, given: dict) -> dict:
        known = {item.name: item for item in self.parameters}
        if unknown := sorted(set(given) - set(known)):
            raise CommandError(f"Unknown parameters: {', '.join(unknown)}")
        values = {}
        types = {"string": str, "boolean": bool, "integer": int}
        for name, item in known.items():
            value = given.get(name)
            if value is None or value == "" and not item.required:
                value = item.default
            if value is None or isinstance(value, str) and item.required and not value.strip():
                if item.required:
                    raise CommandError(f"The parameter {name} is required")
            elif not isinstance(value, types[item.kind]) or item.kind == "integer" and isinstance(value, bool):
                raise CommandError(f"The parameter {name} must be of type {item.kind}")
            elif item.choices and value not in item.choices:
                raise CommandError(f"The parameter {name} must be one of: {', '.join(item.choices)}")
            values[name] = value
        return values


def _load(target: str) -> Callable:
    # I import features on the first call, so the list of commands appears at once.
    module, _, name = target.partition(":")
    return getattr(import_module(f"laitoxx.{module}"), name)


def _extract(args: dict, _cancelled: Cancelled) -> dict:
    entities = _load("features.utilities.ioc_extractor:extract_entities")(args["text"])
    return {"entities": [{"kind": item.kind, "value": item.value} for item in entities]}


def _decode(args: dict, _cancelled: Cancelled) -> dict:
    magic = import_module("laitoxx.features.utilities.text_cipher_engine.magic")
    chains = magic.find_chains(args["text"])
    return {"results": [{
        "steps": [magic.step_name(step) for step in chain.steps], "confidence": chain.level,
        "text": chain.text, "file_type": chain.file_type} for chain in chains]}


def _cipher(args: dict, _cancelled: Cancelled) -> dict:
    options = {"shift": args["shift"]}
    if args["key"]:
        options["key"] = args["key"]
    return {"text": _load("features.utilities.text_cipher_engine:transform")(args["mode"], args["action"], args["text"], options)}


def _cipher_modes() -> tuple[str, ...]:
    return tuple(spec.identifier for spec in _load("features.utilities.text_cipher_engine:SPECS"))


def _email_message(args: dict, _cancelled: Cancelled) -> dict:
    service = import_module("laitoxx.features.osint.email_message.service")
    try:
        return service.analyze_message(args["text"], check_dns=args["dns"])
    except service.MessageError as error:
        raise CommandError(TRANSLATIONS["en"].get(f"em_error_{error}", str(error))) from error


def _hash(args: dict, _cancelled: Cancelled) -> dict:
    modes = _load("features.crypto.hash_tools.hash_identifier:identify_hash")(args["hash"])
    return {"possible_types": [mode.name for mode in modes if not mode.extended]}


def _cidr(args: dict, _cancelled: Cancelled) -> dict:
    network = ipaddress.ip_network(args["network"].strip(), strict=False)
    result = {
        "network": str(network), "first_address": str(network[0]), "last_address": str(network[-1]),
        "addresses": network.num_addresses, "netmask": str(network.netmask), "private": network.is_private,
    }
    if args["address"]:
        result["contains_address"] = ipaddress.ip_address(args["address"].strip()) in network
    return result


def _domain(args: dict, _cancelled: Cancelled) -> dict:
    return _load("features.web_audit.domain_intelligence:collect_domain_intelligence")(args["domain"])


def _site(args: dict, _cancelled: Cancelled) -> dict:
    return _load("features.web_audit.site_passport.service:collect_site_passport")(args["url"], deep=args["deep"])


def _related(args: dict, cancelled: Cancelled) -> dict:
    transforms = import_module("laitoxx.app.transforms")
    node = Node.from_type(args["value"], args["type"])
    available = {transform.identifier: (transform, value) for transform, value in transforms.transforms_for(node)}
    if args["step"] not in available:
        names = ", ".join(available) or "none, check the type and the value"
        raise CommandError(f"This step does not fit the value. Available steps: {names}")
    transform, value = available[args["step"]]
    result = transform.run(value, cancelled)
    graph = Graph(name=args["value"])
    graph.add_node(node)
    transforms.apply_result(graph, node, result.items, result.facts, transform.identifier)
    return {
        "found": [{"label": item.label, "type": item.node_type, "relation": item.relation, "description": item.description,
                   "details": {key: value for key, value in item.metadata.items() if value}} for item in result.items],
        "facts": {key: value for key, value in result.facts.items() if value}, "graph": graph.to_dict(),
    }


def _related_steps() -> tuple[str, ...]:
    return tuple(transform.identifier for transform in _load("app.transforms:TRANSFORMS"))


def _ip(args: dict, cancelled: Cancelled) -> dict:
    network = import_module("laitoxx.app.transforms.network")
    address = str(ipaddress.ip_address(args["address"].strip()))
    result: dict[str, Any] = {"address": address, "facts": {}, "found": [], "errors": {}}
    if not ipaddress.ip_address(address).is_global:
        raise CommandError("This address belongs to a private or reserved network")
    for step in (network.reverse_dns, network.network_owner, network.open_ports):
        if cancelled():
            break
        try:
            answer = step(address, cancelled)
        except Exception as error:
            result["errors"][step.__name__] = str(error)[:300]
            continue
        result["facts"] |= {key: value for key, value in answer.facts.items() if value}
        result["found"] += [{"label": item.label, "type": item.node_type, "relation": item.relation} for item in answer.items]
    return result


def _contact(kind: str) -> Callable[[dict, Cancelled], dict]:
    def run(args: dict, cancelled: Cancelled) -> dict:
        report = _load("features.osint.contact_lookup.service:lookup_contacts")(
            args[kind], kind, registration=args["registration"], cancelled=cancelled)
        if kind == "phone":
            report["phone_profile"] = _load("features.osint.contact_lookup.phone_metadata:describe_phone")(report["query"])
        else:
            report["mail_domain"] = _load("features.osint.email_osint:inspect_mail_domain")(report["query"].rsplit("@", 1)[1])
        return report

    return run


def _brief_contact(report: dict) -> dict:
    rows = report["results"]
    result = {key: report[key] for key in ("query", "phone_profile", "mail_domain") if key in report}
    result["found"] = [
        {"source": row["source"], "url": row["final_url"] or row["url"], "information": row["information"], "profiles": row["profiles"]}
        for row in rows if row["status"] == "found"]
    result["not_found"] = [row["source"] for row in rows if row["status"] == "no_data"]
    # I name the sources without an answer, because silence is not a proof of absence.
    result["unchecked"] = {row["source"]: row["reason"] for row in rows if row["status"] == "unchecked"}
    return result


def _username(args: dict, cancelled: Cancelled) -> dict:
    catalog = _load("features.osint.username_osint.site_db:SiteDB")()
    catalog.load()
    if args["mode"] == "api":
        sites = [site for site in catalog.select("full") if site.engine == "public_api"]
    else:
        sites = catalog.select(args["mode"])
    username = args["username"].strip().removeprefix("@")
    checker = _load("features.osint.username_osint.checker:UsernameChecker")(sites)
    checker.progress_callback = lambda *_event: checker.cancel() if cancelled() else None
    rows = [{
        "site": row.site_name, "url": row.url, "profile_url": row.profile_url or "", "category": row.category, "status": row.status,
        "confidence": row.confidence_pct, "evidence": "; ".join(row.evidence), "display_name": row.display_name, "bio": row.bio,
        "account_id": row.account_id, "observed_username": row.observed_username,
        "profile_facts": dict(row.profile_facts), "profile_links": list(row.profile_links),
    } for row in checker.check_username(username)]
    return {"username": username, "results": rows, "confidence_scope": "Account existence only; one name may belong to different people"}


def _brief_username(report: dict) -> dict:
    rows = report["results"]
    found = [{key: value for key, value in row.items() if value} for row in rows if row["status"] in {"confirmed", "probable"}]
    return {"username": report["username"], "checked": len(rows), "found": found, "note": report["confidence_scope"]}


_REGISTRATION = "Also ask services whether an account is registered. Nothing is sent to the owner of the contact"


def commands() -> dict[str, Command]:
    text = Parameter("text", "Text to process", required=True)
    items = (
        Command("extract", "Find IP addresses, domains, URLs, emails, phones, hashes and wallets in a text", (text,), _extract, network=False),
        Command("decode", "Detect how a text was encoded and decode it: chains of encodings, simple ciphers, keyboard layout, character set",
                (text,), _decode, network=False),
        Command("cipher", "Encode or decode a text with a chosen method", (
            Parameter("mode", "Method", required=True, choices=_cipher_modes()), text,
            Parameter("action", "Direction", default="encode", choices=("encode", "decode")),
            Parameter("shift", "Shift of the Caesar cipher", "integer", default=3), Parameter("key", "Key of a classical cipher", default=""),
        ), _cipher, network=False),
        Command("email-message", "Analyze an email with headers: route, SPF, DKIM, DMARC, forged sender, misleading links, attachments", (
            Parameter("text", "Source of the email or only its headers", required=True),
            Parameter("dns", "Request keys of the sender from DNS to verify the signature", "boolean", default=False),
        ), _email_message, report_kind="email_message"),
        Command("hash-type", "Name possible types of a hash", (Parameter("hash", "Hash", required=True),), _hash, network=False),
        Command("cidr", "Describe an IPv4 or IPv6 network", (
            Parameter("network", "Network, for example 192.168.1.0/24", required=True),
            Parameter("address", "Check whether the network contains this address", default=""),
        ), _cidr, network=False),
        Command("domain", "Collect DNS, registration, HTTP and certificate data of a domain",
                (Parameter("domain", "Domain or URL", required=True),), _domain, report_kind="domain_intel"),
        Command("site", "Check a website: technologies, security headers, certificate, cookies, grade", (
            Parameter("url", "Address of the website", required=True),
            Parameter("deep", "Also look for exposed files and open redirects. Only for websites you are allowed to test", "boolean", default=False),
        ), _site, report_kind="site_passport"),
        Command("ip", "Show the owner, the place, the domain and known open ports of a public IP address",
                (Parameter("address", "IP address", required=True),), _ip),
        Command("email", "Look for public information about an email address", (
            Parameter("email", "Email address", required=True), Parameter("registration", _REGISTRATION, "boolean", default=False),
        ), _contact("email"), report_kind="email_osint", brief=_brief_contact),
        Command("phone", "Look for public information about a phone number", (
            Parameter("phone", "Number in the international format, for example +442079460958", required=True),
            Parameter("registration", _REGISTRATION, "boolean", default=False),
        ), _contact("phone"), report_kind="phone_osint", brief=_brief_contact),
        Command("username", "Find public accounts with a username", (
            Parameter("username", "Username", required=True),
            Parameter("mode", "api: about 20 services with exact answers; quick: 120 sites; standard: 500 sites", default="api",
                      choices=("api", "quick", "standard", "full")),
        ), _username, report_kind="username_osint", brief=_brief_username),
        Command("related", "Make one step from a value to related data, as in the graph editor. Found values are not searched further", (
            Parameter("type", "Type of the value, for example Website, IP, Email, Phone, Username, URL", required=True, choices=tuple(NODE_TYPES)),
            Parameter("value", "Value", required=True),
            Parameter("step", "Kind of related data", required=True, choices=_related_steps()),
        ), _related, brief=lambda report: {key: report[key] for key in ("found", "facts")}),
    )
    return {item.name: item for item in items}
