from __future__ import annotations

from laitoxx.shared import identifiers as ident
from laitoxx.shared.graph.model import Node

from . import identity, network
from .model import Found, Transform, TransformError, TransformResult, apply_result, host_value, of_type, username_value

__all__ = ["TRANSFORMS", "Found", "Transform", "TransformError", "TransformResult", "apply_result", "transforms_for"]

_email = of_type("Email", ident.email)
_phone = of_type("Phone", ident.phone)
_address = of_type("IP", ident.ip_address)


def _links(node: Node) -> str:
    return str(node.metadata.get("profile_links") or "")


TRANSFORMS = (
    Transform("page_host", of_type("URL", ident.web_url), network.page_host, offline=True),
    Transform("subdomains", host_value, network.subdomains),
    Transform("dns_records", host_value, network.dns_records),
    Transform("registration", host_value, network.registration),
    Transform("certificate", host_value, network.certificate),
    Transform("reverse_dns", _address, network.reverse_dns),
    Transform("network_owner", _address, network.network_owner),
    Transform("open_ports", _address, network.open_ports),
    Transform("split_email", _email, identity.split_email, offline=True),
    Transform("email_sources", _email, identity.email_sources),
    Transform("email_registrations", _email, identity.email_registrations),
    Transform("phone_plan", _phone, identity.phone_plan, offline=True),
    Transform("phone_sources", _phone, identity.phone_sources),
    Transform("phone_registrations", _phone, identity.phone_registrations),
    Transform("public_accounts", username_value, identity.public_accounts),
    Transform("published_links", _links, identity.published_links, offline=True),
    Transform("mentioned_entities", lambda node: node.description.strip(), identity.mentioned_entities, offline=True),
)


def transforms_for(node: Node) -> list[tuple[Transform, str]]:
    return [(transform, value) for transform in TRANSFORMS if (value := transform.value(node))]
