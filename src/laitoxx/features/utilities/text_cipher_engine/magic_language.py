from __future__ import annotations

import json
import re

# I keep the most frequent letter pairs: they cover about half of ordinary text and about 7 percent of random letters.
_ENGLISH = frozenset(
    "th he in er an re on at en nd ti es or te of ed is it al ar st to nt ng se ha as ou io le ve co me de hi ri ro ic ne ea ra "
    "ce li ch ll be ma si om ur ec us ss la el ho wo ld lo ee ay ow so no pe".split()
)
_RUSSIAN = frozenset(
    "ст но то на ен ов ни ра во ко ал по ре ер ол пр ка ли ос не го та ро ла ть ва од ет ом ес от ел ти те ки ор ло ат ин ит "
    "де да ле ск ан ив ог ма ми ри ве ем со ог ил он ак ие ия ый ой ам их ас ль их же из мо ме ви ит бы до тр ед за вы ди см ше ит ир".split()
)
_WORD = re.compile(r"[a-z]+|[а-яё]+")
_SPLIT = re.compile(r"[\s_{}'\u2019-]+")
_PLAIN = re.compile(r"[^\w]*(?:[A-ZА-ЯЁ]?[a-zа-яё]+|[A-ZА-ЯЁ]+)[^\w]*")
_STRUCTURE = re.compile(r"https?://[^\s]{4,}|[\w.+-]+@[\w-]+\.[a-z]{2,}|\b\w{2,12}\{[^{}\s]{4,}\}", re.IGNORECASE)
_SAMPLE = 4000

SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "PNG"), (b"\xff\xd8\xff", "JPEG"), (b"GIF8", "GIF"), (b"%PDF-", "PDF"), (b"PK\x03\x04", "ZIP"),
    (b"Rar!\x1a\x07", "RAR"), (b"7z\xbc\xaf\x27\x1c", "7-Zip"), (b"\x7fELF", "ELF"), (b"SQLite format 3\x00", "SQLite"),
)


def language(text: str) -> float:
    # I return 0 for noise and 1 for ordinary English or Russian; short words get less trust.
    pairs = known = 0
    for word in _WORD.findall(text[:_SAMPLE].casefold()):
        model = _RUSSIAN if word[0] > "z" else _ENGLISH
        pairs += len(word) - 1
        known += sum(word[index : index + 2] in model for index in range(len(word) - 1))
    if pairs < 3:
        return 0.0
    return min(1.0, max(0.0, known / pairs - 0.12) / 0.33) * min(1.0, pairs / 5)


def natural(text: str) -> bool:
    # I tell sentences from codes, hashes and addresses, whose letters may form frequent pairs by accident.
    words = [word for word in _SPLIT.split(text[:_SAMPLE]) if any(char.isalpha() for char in word)]
    plain = sum(bool(_PLAIN.fullmatch(word)) for word in words)
    return sum(len(word) - 1 for word in words) >= 7 and plain >= len(words) * 0.8


def readable(data: bytes) -> str | None:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not text.strip() or any(not (char.isprintable() or char in "\r\n\t") for char in text[:_SAMPLE]):
        return None
    return text


def structured(text: str) -> bool:
    if _STRUCTURE.search(text[:_SAMPLE]):
        return True
    if text.lstrip()[:1] not in ("{", "["):
        return False
    try:
        return isinstance(json.loads(text), (dict, list))
    except (ValueError, RecursionError):
        return False


def file_type(data: bytes) -> str:
    return next((name for signature, name in SIGNATURES if data.startswith(signature)), "")
