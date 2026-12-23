from __future__ import annotations

import base64
import binascii
import bz2
import html
import json
import lzma
import re
import zlib
from collections.abc import Iterator
from urllib.parse import unquote_to_bytes

from .magic_language import language, natural, readable, structured
from .registry import transform

MAX_OUTPUT = 1_000_000
# I use a proof of 12 bits or more as certain: the chance of a coincidence is below one in four thousand.
CERTAIN = 12.0

Step = tuple[str, str, bytes, float]

_LATIN = "abcdefghijklmnopqrstuvwxyz"
_CYRILLIC = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
_KEYS_EN = "`qwertyuiop[]asdfghjkl;'zxcvbnm,.~QWERTYUIOP{}ASDFGHJKL:\"ZXCVBNM<>"
_KEYS_RU = "ёйцукенгшщзхъфывапролджэячсмитьбюЁЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ"
_MOJIBAKE = (
    ("cp1251", "utf-8"), ("cp1252", "utf-8"), ("latin-1", "utf-8"), ("cp866", "utf-8"), ("latin-1", "cp1251"), ("cp1252", "cp1251"),
    ("cp866", "cp1251"), ("cp1251", "cp866"), ("koi8-r", "cp1251"), ("cp1251", "koi8-r"), ("latin-1", "cp866"), ("latin-1", "koi8-r"),
)


def _proof(data: bytes) -> float:
    # I count how unlikely it is for random bytes to form text: about 1.4 bits per byte.
    return 1.4 * len(data) if readable(data) is not None else 0.0


def _base64(compact: str) -> bytes | None:
    if len(compact) < 6 or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}|[A-Za-z0-9_-]+={0,2}", compact):
        return None
    body = compact.rstrip("=").replace("-", "+").replace("_", "/")
    try:
        return base64.b64decode(body + "=" * (-len(body) % 4), validate=True)
    except (binascii.Error, ValueError):
        return None


def _jwt(compact: str) -> bytes | None:
    parts = compact.split(".")
    if len(parts) != 3 or not compact.startswith("eyJ"):
        return None
    try:
        header, payload = (json.loads(_base64(part) or b"") for part in parts[:2])
    except (ValueError, RecursionError):
        return None
    return json.dumps({"header": header, "payload": payload}, ensure_ascii=False, indent=2).encode()


def _number_codes(text: str) -> bytes | None:
    if not re.fullmatch(r"\d{2,3}(?:[\s,;]+\d{2,3}){3,}", text):
        return None
    values = [int(value) for value in re.findall(r"\d+", text)]
    return bytes(values) if max(values) < 256 else None


def _encodings(text: str) -> Iterator[Step]:
    compact = re.sub(r"\s+", "", text)
    bits = re.sub(r"[\s,_]", "", text)
    if len(bits) >= 16 and len(bits) % 8 == 0 and not bits.strip("01"):
        yield "binary", "", int(bits, 2).to_bytes(len(bits) // 8, "big"), 0.0
        return
    digits = re.sub(r"0x|\\x|[\s:,-]", "", text, flags=re.IGNORECASE)
    if len(digits) >= 6 and len(digits) % 2 == 0 and re.fullmatch(r"[0-9a-fA-F]+", digits):
        yield "hex", "", bytes.fromhex(digits), 0.0
    if (codes := _number_codes(text)) is not None:
        yield "char_codes", "", codes, 0.0
    if (token := _jwt(compact)) is not None:
        yield "jwt", "", token, CERTAIN
    if (data := _base64(compact)) is not None:
        yield "base64", "", data, 0.0
    if len(compact) >= 8 and re.fullmatch(r"[A-Z2-7]+={0,6}", compact):
        yield from _attempt("base32", lambda: base64.b32decode(compact.rstrip("=") + "=" * (-len(compact.rstrip("=")) % 8)))
    if len(compact) >= 8 and not re.search(r"\s", text):
        wrapped = text.startswith("<~")
        yield from _attempt("ascii85", lambda: base64.a85decode(text, adobe=wrapped))
        if re.fullmatch(r"[0-9A-Z $%*+\-./:]+", text):
            yield from _attempt("base45", lambda: transform("base45", "decode", text).encode())


def _markers(text: str) -> Iterator[Step]:
    if re.search(r"%[0-9a-fA-F]{2}", text):
        yield "url", "", unquote_to_bytes(text), CERTAIN
    if re.search(r"&(?:#\d+|#x[0-9a-fA-F]+|[A-Za-z]{2,8});", text):
        yield "html", "", html.unescape(text).encode(), CERTAIN
    if re.search(r"\\u[0-9a-fA-F]{4}|\\x[0-9a-fA-F]{2}", text):
        yield from _attempt("unicode_escape", lambda: transform("unicode_escape", "decode", text).encode(), CERTAIN)
    if re.search(r"=[0-9A-F]{2}=?", text) and re.search(r"(?:=[0-9A-F]{2}){2}|=20|=3D|=\r?\n", text):
        yield "quoted_printable", "", binascii.a2b_qp(text.encode()), CERTAIN
    if "xn--" in text.casefold():
        yield from _attempt("punycode", lambda: transform("punycode", "decode", text.casefold()).encode(), CERTAIN)
    if len(text) >= 5 and re.fullmatch(r"[.\-/\s]+", text) and re.search(r"[.-]\s+[.\-/]", text):
        decoded = transform("morse", "decode", re.sub(r"\s*/\s*", " / ", text))
        if "?" not in decoded:
            yield "morse", "", decoded.encode(), CERTAIN
    if re.search("[\u2801-\u28ff]", text):
        yield from _attempt("braille", lambda: transform("braille", "decode", text).encode(), CERTAIN)


def _attempt(name: str, decode, proof: float = 0.0) -> Iterator[Step]:
    try:
        yield name, "", decode(), proof
    except (ValueError, LookupError, OverflowError):
        return


def _shift(text: str, amount: int) -> str:
    table = {}
    for alphabet in (_LATIN, _CYRILLIC):
        offset = amount % len(alphabet)
        rotated = alphabet[offset:] + alphabet[:offset]
        table |= str.maketrans(alphabet + alphabet.upper(), rotated + rotated.upper())
    return text.translate(table)


def _substitutions(text: str) -> Iterator[tuple[str, str, str]]:
    folded = text.casefold()
    size = len(_CYRILLIC) if re.search("[а-яё]", folded) else len(_LATIN)
    for amount in range(1, size):
        # I show the shift that was used for encryption, therefore it is the opposite of the decoding shift.
        yield "caesar", str(size - amount), _shift(text, amount)
    mirrored = {}
    for alphabet in (_LATIN, _CYRILLIC):
        mirrored |= str.maketrans(alphabet + alphabet.upper(), alphabet[::-1] + alphabet[::-1].upper())
    yield "atbash", "", text.translate(mirrored)
    yield "rot47", "", transform("rot47", "decode", text)
    yield "reverse", "", text[::-1]
    yield "keyboard", "EN > RU", text.translate(str.maketrans(_KEYS_EN, _KEYS_RU))
    yield "keyboard", "RU > EN", text.translate(str.maketrans(_KEYS_RU, _KEYS_EN))
    if not text.isascii():
        for wrong, right in _MOJIBAKE:
            try:
                yield "charset", f"{wrong} > {right}", text.encode(wrong).decode(right)
            except UnicodeError:
                continue


def _ciphers(text: str) -> Iterator[Step]:
    current = language(text)
    if current >= 0.6 or structured(text):
        return
    sample = text[:1000]
    best: dict[str, tuple[float, str, str]] = {}
    for name, detail, decoded in _substitutions(sample):
        score = language(decoded) if natural(decoded) else 0.0
        if score > best.get(name, (0.0, "", ""))[0]:
            best[name] = (score, detail, decoded)
    for name, (score, detail, _decoded) in best.items():
        if score < max(0.5, current + 0.25):
            continue
        full = next(value for key, info, value in _substitutions(text) if (key, info) == (name, detail))
        yield name, detail, full.encode(), CERTAIN * score * 0.8


def _unpack(data: bytes) -> Iterator[Step]:
    # I stop at the output limit, so a compression bomb cannot fill the memory.
    formats = (
        ("gzip", data[:2] == b"\x1f\x8b", lambda: zlib.decompressobj(31).decompress(data, MAX_OUTPUT)),
        ("zlib", data[:1] == b"\x78", lambda: zlib.decompressobj().decompress(data, MAX_OUTPUT)),
        ("bzip2", data[:3] == b"BZh", lambda: bz2.BZ2Decompressor().decompress(data, MAX_OUTPUT)),
        ("xz", data[:6] == b"\xfd7zXZ\x00", lambda: lzma.LZMADecompressor(memlimit=64 << 20).decompress(data, MAX_OUTPUT)),
    )
    for name, matches, unpack in formats:
        if matches:
            try:
                yield name, "", unpack(), CERTAIN
            except (zlib.error, OSError, ValueError, lzma.LZMAError, EOFError):
                continue


def _binary(data: bytes) -> Iterator[Step]:
    yield from _unpack(data)
    pairs = len(data) // 2
    if pairs >= 2 and len(data) % 2 == 0:
        for codec, zeros in (("utf-16-le", data[1::2]), ("utf-16-be", data[::2])):
            if zeros.count(0) >= pairs * 0.6 or data[:2] in (b"\xff\xfe", b"\xfe\xff"):
                try:
                    yield "utf16", codec.upper(), data.decode(codec).lstrip("\ufeff").encode(), CERTAIN
                except UnicodeError:
                    continue
    if len(data) >= 12:
        yield from _single_byte_xor(data)


def _single_byte_xor(data: bytes) -> Iterator[Step]:
    sample = data[:400]
    score, key = 0.0, 0
    for candidate in range(1, 256):
        text = readable(sample.translate(bytes(value ^ candidate for value in range(256))))
        if text and (rating := language(text)) > score:
            score, key = rating, candidate
    if score >= 0.7:
        yield "xor", f"0x{key:02X}", data.translate(bytes(value ^ key for value in range(256))), CERTAIN * score * 0.8


def next_steps(data: bytes) -> Iterator[Step]:
    text = readable(data)
    if text is None:
        yield from _binary(data)
        return
    text = text.strip()
    if len(text) < 4:
        return
    for name, detail, output, proof in _encodings(text):
        yield name, detail, output, proof or _proof(output)
    if re.match(r"={1,2}[A-Za-z0-9+/]{5,}$", text):
        yield "reverse", "", text[::-1].encode(), CERTAIN
    yield from _markers(text)
    yield from _ciphers(text)
