from __future__ import annotations

import hashlib
import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Entity:
    kind: str
    value: str

    @property
    def graph_type(self) -> str:
        return {
            "ip": "IP",
            "domain": "Domain",
            "url": "URL",
            "email": "Email",
            "phone": "Phone",
            "username": "Username",
            "hash": "ThreatIndicator",
            "jwt": "Document",
            "cve": "Vulnerability",
            "btc": "ThreatIndicator",
            "eth": "ThreatIndicator",
            "xno": "ThreatIndicator",
            "file": "Document",
        }.get(self.kind, "Custom")


FILE_EXTENSIONS = frozenset(
    {
        "exe", "dll", "sys", "drv", "ocx", "cpl", "scr", "msi", "msp", "bat", "cmd", "ps1", "psm1",
        "vbs", "vbe", "js", "jse", "wsf", "wsh", "hta", "lnk", "jar", "apk", "ipa", "dmg", "pkg", "deb",
        "rpm", "elf", "bin", "so", "dylib", "py", "pyc", "sh", "pl", "rb", "php", "asp", "aspx", "jsp",
        "doc", "docx", "docm", "xls", "xlsx", "xlsm", "ppt", "pptx", "pptm", "rtf", "pdf", "txt", "log",
        "csv", "json", "xml", "yml", "yaml", "ini", "cfg", "conf", "dat", "tmp", "bak", "db", "sqlite",
        "zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz", "iso", "img", "vhd", "vhdx", "cab",
        "png", "jpg", "jpeg", "gif", "bmp", "svg", "ico", "webp", "mp3", "mp4", "avi", "mov", "mkv", "wav",
        "htm", "html", "css", "md", "eml", "msg", "one", "chm", "reg", "inf", "torrent",
    }
)

TOOL_BY_KIND = {
    "ip": "Check IP",
    "domain": "Domain Intelligence",
    "url": "Domain Intelligence",
    "email": "Email OSINT",
    "phone": "Phone OSINT",
    "username": "Search Nick",
    "hash": "Hash Identifier",
    "jwt": "JWT Analyzer",
}

_REFANG_RULES = (
    (re.compile(r"\bh[xX]{2}p(s?)(?=\[?:|://)", re.I), r"http\1"),
    (re.compile(r"\bfxp(?=\[?:|://)", re.I), "ftp"),
    (re.compile(r"\[:\]//|\[://\]|\(:\)//"), "://"),
    (re.compile(r"\s*(?:\[\s*(?:\.|dot)\s*\]|\(\s*(?:\.|dot)\s*\)|\{\s*(?:\.|dot)\s*\}|<\s*(?:\.|dot)\s*>)\s*", re.I), "."),
    (re.compile(r"\\\."), "."),
    (re.compile(r"\s*(?:\[\s*(?:@|at)\s*\]|\(\s*(?:@|at)\s*\)|\{\s*(?:@|at)\s*\})\s*", re.I), "@"),
)

_TRAILING_URL = ".,;:!?)]}'\">"
_LABEL = r"(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?)"

PATTERNS = {
    "url": re.compile(r"\b(?:https?|ftp)://[^\s<>\"'`]+", re.I),
    "email": re.compile(rf"(?<![\w.+-])[\w.+-]+@(?:{_LABEL}\.)+[A-Z]{{2,63}}(?![\w-])", re.I),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
    "cve": re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I),
    "eth": re.compile(r"\b0x[a-fA-F0-9]{40}\b"),
    "btc": re.compile(r"(?<![A-Za-z0-9])(?:bc1[ac-hj-np-z02-9]{11,71}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})(?![A-Za-z0-9])"),
    "xno": re.compile(r"(?<![A-Za-z0-9_])(?:nano|xrb)_[13][13-9a-km-uw-z]{59}(?![A-Za-z0-9_])"),
    "hash": re.compile(
        r"(?<![A-Fa-f0-9])(?:[A-Fa-f0-9]{128}|[A-Fa-f0-9]{64}|[A-Fa-f0-9]{40}|[A-Fa-f0-9]{32})(?![A-Fa-f0-9])"
    ),
    "ip": re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?(?![\d.])"),
    "ipv6": re.compile(r"(?<![\w:])(?:[A-F0-9]{0,4}:){2,7}[A-F0-9]{0,4}(?![\w:])", re.I),
    "file": re.compile(
        r"(?<![\w/\\.-])[\w-][\w.-]{0,200}\.(" + "|".join(sorted(FILE_EXTENSIONS, key=len, reverse=True)) + r")(?![\w.-]*\w)",
        re.I,
    ),
    "phone": re.compile(
        r"(?<![\w+.-])(?:\+\d{1,3}[\s.-]?(?:\(\d{1,4}\)[\s.-]?)?\d{1,4}(?:[\s.-]?\d{2,4}){1,4}"
        r"|[78][\s.-]?\(\d{3,4}\)[\s.-]?\d{2,3}(?:[\s.-]?\d{2}){2}"
        r"|\(\d{3}\)\s?\d{3}[\s.-]\d{4}|\d{3}[.-]\d{3}[.-]\d{4})(?![\w-])"
    ),
    "username": re.compile(r"(?<![\w@./])@[A-Za-z0-9_]{3,32}\b"),
    "domain": re.compile(rf"(?<![@\w.-])(?:{_LABEL}\.)+[A-Z]{{2,63}}(?![\w-])", re.I),
}

ORDER = ("url", "email", "jwt", "cve", "eth", "btc", "xno", "hash", "ip", "ipv6", "file", "phone", "username", "domain")

_BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_NANO = "13456789abcdefghijkmnopqrstuwxyz"


def refang(text: str) -> str:
    result = text or ""
    for pattern, replacement in _REFANG_RULES:
        result = pattern.sub(replacement, result)
    return result


def _valid_base58check(value: str) -> bool:
    number = 0
    for char in value:
        index = _BASE58.find(char)
        if index < 0:
            return False
        number = number * 58 + index
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    raw = b"\x00" * (len(value) - len(value.lstrip("1"))) + raw
    if len(raw) != 25:
        return False
    checksum = hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4]
    return checksum == raw[-4:]


def _bech32_polymod(values: list[int]) -> int:
    generator = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    checksum = 1
    for value in values:
        top = checksum >> 25
        checksum = (checksum & 0x1FFFFFF) << 5 ^ value
        for index in range(5):
            checksum ^= generator[index] if (top >> index) & 1 else 0
    return checksum


def _valid_bech32(value: str) -> bool:
    hrp, _, data = value.lower().rpartition("1")
    if hrp != "bc" or len(data) < 6 or any(char not in _BECH32 for char in data):
        return False
    expanded = [ord(char) >> 5 for char in hrp] + [0] + [ord(char) & 31 for char in hrp]
    return _bech32_polymod(expanded + [_BECH32.index(char) for char in data]) in {1, 0x2BC830A3}


def _valid_nano(value: str) -> bool:
    # I decode 60 base32 characters: 4 zero padding bits, the 32-byte public key,
    # I then expect a 5-byte BLAKE2b checksum of the key in reverse byte order.
    number = 0
    for char in value.partition("_")[2]:
        index = _NANO.find(char)
        if index < 0:
            return False
        number = number << 5 | index
    raw = number.to_bytes(38, "big")
    key, checksum = raw[1:33], raw[33:]
    return raw[0] == 0 and hashlib.blake2b(key, digest_size=5).digest()[::-1] == checksum


def _valid_domain(value: str, strict: bool = True) -> bool:
    labels = value.lower().split(".")
    tld = labels[-1]
    if len(labels) < 2 or not tld.isalpha() or len(tld) < 2:
        return False
    return not (strict and tld in FILE_EXTENSIONS)


def _normalize(kind: str, raw: str) -> tuple[str, str] | None:
    value = raw
    if kind == "url":
        value = raw.rstrip(_TRAILING_URL)
        host = urlsplit(value).hostname or ""
        if not host or ("." not in host and host != "localhost" and ":" not in host):
            return None
        return kind, value
    if kind == "email":
        return kind, value.lower()
    if kind == "cve":
        return kind, value.upper()
    if kind == "eth":
        return kind, value
    if kind == "btc":
        valid = _valid_bech32(value) if value.lower().startswith("bc1") else _valid_base58check(value)
        return (kind, value) if valid else None
    if kind == "xno":
        return (kind, value) if _valid_nano(value) else None
    if kind == "hash":
        if value.isdigit():
            return None
        return kind, value.lower()
    if kind == "ip":
        try:
            if "/" in value:
                ipaddress.ip_network(value, strict=False)
            else:
                ipaddress.ip_address(value)
        except ValueError:
            return None
        return kind, value
    if kind == "ipv6":
        if value.count(":") < 2 or ("::" not in value and value.count(":") != 7):
            return None
        try:
            return "ip", str(ipaddress.IPv6Address(value))
        except ValueError:
            return None
    if kind == "phone":
        digits = re.sub(r"\D", "", value)
        if not 7 <= len(digits) <= 15:
            return None
        return kind, ("+" if value.startswith("+") else "") + digits
    if kind == "username":
        return kind, value
    if kind == "domain":
        value = value.rstrip(".").lower()
        return (kind, value) if _valid_domain(value) else None
    return kind, value


def extract_entities(text: str) -> list[Entity]:
    source = refang(text)
    found: list[tuple[int, Entity]] = []
    occupied: list[tuple[int, int]] = []
    for kind in ORDER:
        for match in PATTERNS[kind].finditer(source):
            start, end = match.span()
            if any(start < taken_end and end > taken_start for taken_start, taken_end in occupied):
                continue
            normalized = _normalize(kind, match.group(0))
            if normalized is None:
                continue
            entity_kind, value = normalized
            found.append((start, Entity(entity_kind, value)))
            occupied.append((start, end))
            if entity_kind == "url":
                host = (urlsplit(value).hostname or "").lower()
                try:
                    ipaddress.ip_address(host)
                    found.append((start, Entity("ip", host)))
                except ValueError:
                    if host and _valid_domain(host, strict=False):
                        found.append((start, Entity("domain", host)))
            elif entity_kind == "email":
                found.append((start, Entity("domain", value.rsplit("@", 1)[-1])))
    result: list[Entity] = []
    seen = set()
    for _, entity in sorted(found, key=lambda item: item[0]):
        key = (entity.kind, entity.value.lower())
        if key not in seen:
            seen.add(key)
            result.append(entity)
    return result


KIND_TITLES = {
    "url": "URLs",
    "domain": "Domains",
    "ip": "IP addresses",
    "email": "Emails",
    "phone": "Phones",
    "username": "Usernames",
    "hash": "Hashes",
    "jwt": "JWT tokens",
    "cve": "CVE identifiers",
    "btc": "Bitcoin wallets",
    "eth": "Ethereum wallets",
    "xno": "Nano (XNO) wallets",
    "file": "File names",
}


def _hash_label(value: str) -> str:
    return {32: "MD5", 40: "SHA1", 64: "SHA256", 128: "SHA512"}.get(len(value), "HASH")


def ioc_extractor_tool(text: str | None = None):
    if text is None:
        text = input()
    entities = extract_entities(text)
    if not entities:
        print("No indicators found.")
        return []
    if refang(text) != text:
        print("[INFO] Defanged indicators were normalized (hxxp, [.], [@]).")
    grouped: dict[str, list[Entity]] = {}
    for entity in entities:
        grouped.setdefault(entity.kind, []).append(entity)
    for kind in KIND_TITLES:
        items = grouped.get(kind)
        if not items:
            continue
        print(f"\n{KIND_TITLES[kind]} ({len(items)}):")
        for entity in items:
            suffix = f"  [{_hash_label(entity.value)}]" if kind == "hash" else ""
            print(f"  [{entity.kind.upper()}] {entity.value}{suffix}")
    print(f"\nTotal: {len(entities)}")
    return entities
