from __future__ import annotations

import email
import re
from dataclasses import dataclass, field
from email.header import decode_header
from email.message import Message
from email.policy import compat32
from email.utils import getaddresses

MAX_BYTES = 40 * 1024 * 1024
_EXPECTED = {"from", "to", "subject", "received", "return-path", "message-id", "date"}
_COMPOUND = {
    "co", "com", "org", "net", "gov", "edu", "ac", "mil", "gob", "gen", "or", "ne", "go", "k12", "in", "biz", "info", "web",
}


class MessageError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class ParsedMessage:
    raw: bytes
    message: Message
    headers: list[tuple[str, str]]
    text: str = ""
    html: str = ""
    parts: list[Message] = field(default_factory=list)

    def values(self, name: str) -> list[str]:
        return [value for key, value in self.headers if key.casefold() == name.casefold()]

    def first(self, name: str) -> str:
        return next(iter(self.values(name)), "")


def organization(domain: str) -> str:
    # I approximate the public suffix list: a short country zone with a common second level keeps three labels.
    labels = (domain or "").casefold().strip(".").split(".")
    if len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in _COMPOUND:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def domain_of(address: str) -> str:
    return address.rpartition("@")[2].strip(" >.").casefold() if "@" in address else ""


def _bytes_text(value: bytes, charset: str = "") -> str:
    for name in (charset, "utf-8", "cp1251"):
        try:
            return value.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return value.decode("latin-1")


def _raw_text(value) -> str:
    # I restore non-ASCII headers, which the parser keeps as escaped bytes.
    text = str(value)
    if any("\udc80" <= char <= "\udcff" for char in text):
        return _bytes_text(text.encode("utf-8", "surrogateescape"))
    return text


def decode_text(value: str) -> str:
    unfolded = re.sub(r"\r?\n(?=[ \t])", "", value).strip()
    if "=?" not in unfolded:
        return unfolded
    try:
        chunks = decode_header(unfolded)
    except (ValueError, email.errors.HeaderParseError):
        return unfolded
    parts = []
    for chunk, charset in chunks:
        if isinstance(chunk, str):
            parts.append(chunk)
        else:
            parts.append(_bytes_text(chunk, charset or "ascii"))
    return "".join(parts).strip()


def addresses(values: list[str]) -> list[dict]:
    # I split addresses before decoding names, so an encoded name cannot pose as another address.
    result = []
    for name, address in getaddresses([re.sub(r"\r?\n(?=[ \t])", "", value) for value in values]):
        if name or address:
            result.append({"name": decode_text(name), "address": address.strip()})
    return result


def _leaves(message: Message) -> list[Message]:
    # I do not descend into forwarded messages, because their links and files belong to another letter.
    if message.get_content_type() == "message/rfc822" or not message.is_multipart():
        return [message]
    return [leaf for part in message.get_payload() for leaf in _leaves(part)]


def _body(part: Message) -> str:
    payload = part.get_payload(decode=True) or b""
    return _bytes_text(payload, part.get_content_charset() or "")


def filename(part: Message) -> str:
    try:
        name = part.get_filename()
    except (LookupError, ValueError, TypeError):
        name = None
    return decode_text(_raw_text(name)) if name else ""


def parse_message(source: bytes | str) -> ParsedMessage:
    raw = source.encode("utf-8", "surrogateescape") if isinstance(source, str) else bytes(source)
    if len(raw) > MAX_BYTES:
        raise MessageError("too_large")
    if raw.startswith(b"\xd0\xcf\x11\xe0"):
        raise MessageError("outlook")
    raw = raw.removeprefix(b"\xef\xbb\xbf").lstrip(b"\r\n \t")
    if raw.startswith(b"From "):
        raw = raw.partition(b"\n")[2]
    message = email.message_from_bytes(raw, policy=compat32)
    headers = [(name, _raw_text(value)) for name, value in message.raw_items()]
    if len({name.casefold() for name, _ in headers} & _EXPECTED) < 2:
        raise MessageError("not_email")
    parsed = ParsedMessage(raw, message, headers)
    texts, pages = [], []
    for part in _leaves(message):
        kind = part.get_content_type()
        attached = part.get_content_disposition() == "attachment" or bool(filename(part))
        if kind == "text/plain" and not attached:
            texts.append(_body(part))
        elif kind == "text/html" and not attached:
            pages.append(_body(part))
        elif attached or part.get_content_maintype() != "text":
            parsed.parts.append(part)
    parsed.text, parsed.html = "\n".join(texts), "\n".join(pages)
    return parsed
