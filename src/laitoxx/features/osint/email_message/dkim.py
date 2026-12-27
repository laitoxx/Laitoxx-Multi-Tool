from __future__ import annotations

import base64
import binascii
import hashlib
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import load_der_public_key

from laitoxx.core.dns import query_dns


def _tags(value: str) -> dict[str, str]:
    pairs = (part.partition("=") for part in value.split(";"))
    return {name.strip(): content.strip() for name, _, content in pairs if name.strip()}


def _split(raw: bytes) -> tuple[list[tuple[bytes, bytes]], bytes]:
    # I restore CRLF line ends, because saved files often keep only LF while signatures cover CRLF.
    text = re.sub(rb"\r?\n", b"\r\n", raw)
    head, _, body = text.partition(b"\r\n\r\n")
    fields = []
    for line in re.split(rb"\r\n(?![ \t])", head):
        name, separator, _ = line.partition(b":")
        if separator:
            fields.append((name.strip().lower(), line))
    return fields, body


def canonical_body(body: bytes, relaxed: bool) -> bytes:
    if relaxed:
        body = re.sub(rb"[ \t]+(?=\r\n|$)", b"", re.sub(rb"[ \t]+", b" ", body))
    stripped = re.sub(rb"(?:\r\n)+\Z", b"", body)
    if stripped or not relaxed:
        return stripped + b"\r\n"
    return b""


def canonical_header(line: bytes, relaxed: bool) -> bytes:
    if not relaxed:
        return line
    name, _, value = line.partition(b":")
    return name.strip().lower() + b":" + re.sub(rb"[ \t]+", b" ", value.replace(b"\r\n", b"")).strip()


def _signed_data(fields: list[tuple[bytes, bytes]], own: int, tags: dict[str, str], relaxed: bool) -> bytes:
    remaining: dict[bytes, list[bytes]] = {}
    for index, (name, line) in enumerate(fields):
        if index != own:
            remaining.setdefault(name, []).append(line)
    chosen = []
    for name in tags.get("h", "").split(":"):
        lines = remaining.get(name.strip().lower().encode())
        if lines:
            chosen.append(canonical_header(lines.pop(), relaxed) + b"\r\n")
    unsigned = re.sub(rb"([;:\s]b\s*=)[^;]*", rb"\1", fields[own][1], count=1)
    return b"".join(chosen) + canonical_header(unsigned, relaxed)


def _public_key(record: str):
    encoded = re.sub(r"\s", "", _tags(record).get("p", ""))
    if not encoded:
        return None
    data = base64.b64decode(encoded)
    if _tags(record).get("k", "rsa").casefold() == "ed25519":
        return Ed25519PublicKey.from_public_bytes(data)
    return load_der_public_key(data)


def txt_records(name: str) -> list[str]:
    result = []
    for value in query_dns(name, "TXT"):
        chunks = re.findall(r'"((?:[^"\\]|\\.)*)"', value)
        result.append(re.sub(r"\\(.)", r"\1", "".join(chunks)) if chunks else value)
    return result


def _verify(tags: dict[str, str], data: bytes) -> str:
    records = [item for item in txt_records(f"{tags['s']}._domainkey.{tags['d']}") if "p=" in item]
    if not records:
        return "no_key"
    try:
        key = _public_key(records[0])
        if key is None:
            return "revoked"
        signature = base64.b64decode(re.sub(r"\s", "", tags.get("b", "")))
        if isinstance(key, rsa.RSAPublicKey):
            key.verify(signature, data, padding.PKCS1v15(), SHA256())
        elif isinstance(key, Ed25519PublicKey):
            key.verify(signature, hashlib.sha256(data).digest())
        else:
            return "unsupported"
    except InvalidSignature:
        return "invalid"
    except (ValueError, TypeError, binascii.Error):
        return "unsupported"
    return "valid"


def check_signatures(raw: bytes, *, exact: bool, check_dns: bool) -> list[dict]:
    fields, body = _split(raw)
    result = []
    for index, (name, line) in enumerate(fields):
        if name != b"dkim-signature" or len(result) >= 10:
            continue
        tags = _tags(line.partition(b":")[2].decode("latin-1"))
        algorithm = tags.get("a", "").casefold()
        header_mode, _, body_mode = tags.get("c", "simple/simple").casefold().partition("/")
        entry = {
            "domain": tags.get("d", "").casefold(), "selector": tags.get("s", ""), "algorithm": algorithm,
            "partial": "l" in tags, "body": "not_checked", "signature": "not_checked",
        }
        result.append(entry)
        if algorithm not in {"rsa-sha256", "ed25519-sha256"}:
            entry["signature"] = "unsupported"
            continue
        # I skip pasted text, because copying changes spaces and would look like a forged letter.
        if not exact or not body:
            continue
        data = canonical_body(body, body_mode == "relaxed")
        if tags.get("l", "").isdigit():
            data = data[: int(tags["l"])]
        digest = base64.b64encode(hashlib.sha256(data).digest()).decode()
        entry["body"] = "match" if digest == re.sub(r"\s", "", tags.get("bh", "")) else "changed"
        if check_dns and entry["domain"] and entry["selector"]:
            state = _verify(tags, _signed_data(fields, index, tags, header_mode == "relaxed"))
            entry["signature"] = "invalid" if state == "valid" and entry["body"] == "changed" else state
    return result


def dmarc_policy(domain: str, parent: str) -> str:
    for name in dict.fromkeys((domain, parent)):
        for record in txt_records(f"_dmarc.{name}") if name else ():
            if record.casefold().startswith("v=dmarc1"):
                return _tags(record).get("p", "").casefold() or "none"
    # I report a missing policy only when DNS answers for the domain, otherwise the network may be at fault.
    return "missing" if parent and query_dns(parent, "NS") else "unknown"
