from __future__ import annotations

import base64
import codecs
import gzip

import pytest

from laitoxx.features.utilities.text_cipher import _transform
from laitoxx.features.utilities.text_cipher_engine import magic, magic_steps, transform
from laitoxx.features.utilities.text_cipher_engine.magic import find_chains, step_name

ENGLISH = "The quick brown fox jumps over the lazy dog"
RUSSIAN = "Съешь ещё этих мягких французских булок"


def b64(value: str | bytes) -> str:
    return base64.b64encode(value if isinstance(value, bytes) else value.encode()).decode()


def names(chain) -> list[str]:
    return [name for name, _detail in chain.steps]


@pytest.mark.parametrize(("encoded", "steps", "expected"), [
    (b64(ENGLISH), ["base64"], ENGLISH),
    (b64(RUSSIAN), ["base64"], RUSSIAN),
    (b64(b64(ENGLISH)), ["base64", "base64"], ENGLISH),
    (b64(gzip.compress(ENGLISH.encode())), ["base64", "gzip"], ENGLISH),
    (b64(ENGLISH).encode().hex(" "), ["hex", "base64"], ENGLISH),
    (b64(ENGLISH.encode("utf-16-le")), ["base64", "utf16"], ENGLISH),
    (b64(ENGLISH + "!")[::-1], ["reverse", "base64"], ENGLISH + "!"),
    (bytes(char ^ 0x5A for char in ENGLISH.encode()).hex(), ["hex", "xor"], ENGLISH),
    (codecs.encode(ENGLISH, "rot13"), ["caesar"], ENGLISH),
    (transform("atbash", "encode", ENGLISH), ["atbash"], ENGLISH),
    (transform("rot47", "encode", ENGLISH), ["rot47"], ENGLISH),
    (transform("base32", "encode", ENGLISH), ["base32"], ENGLISH),
    (transform("base45", "encode", ENGLISH), ["base45"], ENGLISH),
    (transform("ascii85", "encode", ENGLISH), ["ascii85"], ENGLISH),
    ("ghbdtn rfr ltkf", ["keyboard"], "привет как дела"),
    ("Ïðèâåò, êàê äåëà", ["charset"], "Привет, как дела"),
    ("%D0%9F%D1%80%D0%B8%D0%B2%D0%B5%D1%82", ["url"], "Привет"),
    ("72 101 108 108 111", ["char_codes"], "Hello"),
    (".... . .-.. .-.. --- / .-- --- .-. .-.. -..", ["morse"], "HELLO WORLD"),
    ("xn--e1afmkfd.xn--p1ai", ["punycode"], "пример.рф"),
])
def test_chain_is_found_first(encoded, steps, expected):
    best = find_chains(encoded)[0]
    assert names(best) == steps and best.text == expected


@pytest.mark.parametrize("text", [
    "", "abc", ENGLISH, RUSSIAN, "password", "BadPrivacyclub", "5f4dcc3b5aa765d61d8327deb882cf99", "https://example.com/a", "2026-12-23",
    "550e8400-e29b-41d4-a716-446655440000", "+79161234567", "kX9vQz2LpT7m",
])
def test_plain_text_and_hashes_give_no_false_answer(text):
    assert find_chains(text) == []


def test_caesar_shift_matches_the_manual_mode():
    encoded = transform("caesar", "encode", ENGLISH, {"shift": 7})
    chain = find_chains(encoded)[0]
    assert step_name(chain.steps[0]) == "Caesar (7)"
    assert transform("caesar", "decode", encoded, {"shift": 7}) == chain.text


def test_file_and_token_are_recognised():
    image = find_chains(b64(b"\x89PNG\r\n\x1a\n" + bytes(40)))[0]
    assert (image.file_type, image.size, image.text) == ("PNG", 48, "")
    token = ".".join(b64(part).rstrip("=") for part in ('{"alg":"HS256"}', '{"sub":"ann"}', "signature"))
    chain = find_chains(token)[0]
    assert names(chain) == ["jwt"] and '"sub": "ann"' in chain.text


def test_limits(monkeypatch):
    monkeypatch.setattr(magic_steps, "MAX_OUTPUT", 1000)
    bomb = gzip.compress(b"a b " * 1_000_000)
    steps = list(magic_steps.next_steps(bomb))
    assert steps[0][0] == "gzip" and len(steps[0][2]) == 1000
    with pytest.raises(ValueError):
        find_chains("a" * (magic.MAX_INPUT + 1))


def test_text_mode_for_scripts():
    assert _transform("magic", "decode", b64(ENGLISH)).splitlines() == ["[1] Base64 (high)", ENGLISH]
    assert _transform("magic", "decode", "password").startswith("No decoding")
    assert _transform("magic", "decode", "a" * 300_000).startswith("[error:")
