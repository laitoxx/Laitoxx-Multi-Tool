from __future__ import annotations

import logging
from collections.abc import Callable
from importlib import import_module
from typing import Any

from laitoxx.shared.reports import Report

from .common import TOOL_KINDS, ConsoleContext

CONSOLE_BUILDERS = {
    "IOC Extractor": "console_misc:ioc_extractor",
    "Database search": "console_web:database_search",
    "HTTP Inspector": "console_web:http_inspector",
    "Tech Detector": "console_web:tech_detector",
    "CMS Audit": "console_web:cms_audit",
    "Web Security Tools": "console_web:web_security",
    "Text Hasher": "console_crypto:text_hasher",
    "Hash Identifier": "console_crypto:hash_identifier",
    "Rainbow Table Gen": "console_crypto:rainbow_table",
    "JWT Analyzer": "console_crypto:jwt_analyzer",
    "Text Cipher": "console_crypto:text_cipher",
    "Password Generator": "console_crypto:password_generator",
    "Regex Tester": "console_crypto:regex_tester",
    "CIDR Calculator": "console_crypto:cidr",
}

# I resolve window builders lazily so opening one tool never imports the reporting code of the others.
DATA_BUILDERS = {
    "check_ip": "data_network:check_ip",
    "domain_intel": "data_network:domain_intel",
    "mac_lookup": "data_network:mac_lookup",
    "masscan": "data_network:masscan",
    "email_osint": "data_identity:contact",
    "phone_osint": "data_identity:contact",
    "person_search": "data_identity:person_search",
    "username_osint": "data_identity:username_osint",
    "google_osint": "data_identity:google_osint",
    "web_crawler": "data_web:web_crawler",
    "advanced_web_scanner": "data_web:advanced_web_scanner",
    "image_search": "data_forensic:image_search",
    "metadata_viewer": "data_forensic:metadata_viewer",
    "steganography": "data_forensic:steganography",
    "tongue": "data_ledger:tongue",
    "cognipass": "data_forensic:cognipass",
    "minecraft": "data_minecraft:minecraft",
}


def _resolve(target: str) -> Callable:
    module, _, name = target.partition(":")
    return getattr(import_module(f"{__name__}.{module}"), name)


def console_report(tool: str, input_data: Any, output: str, plugin: Any = None) -> Report | None:
    if not (output or "").strip():
        return None
    context = ConsoleContext(tool, input_data, output, plugin)
    if plugin is not None:
        return _resolve("console_misc:lua_plugin")(context)
    target = CONSOLE_BUILDERS.get(tool)
    try:
        return _resolve(target)(context) if target else _resolve("console_misc:generic")(context)
    except Exception:
        logging.warning("Specialized report builder failed for %s; using the generic layout", tool, exc_info=True)
        return _resolve("console_misc:generic")(context)


def data_report(kind: str, payload: Any, **options) -> Report | None:
    if not payload:
        return None
    return _resolve(DATA_BUILDERS[kind])(payload, **options)


__all__ = ["CONSOLE_BUILDERS", "DATA_BUILDERS", "TOOL_KINDS", "console_report", "data_report"]
