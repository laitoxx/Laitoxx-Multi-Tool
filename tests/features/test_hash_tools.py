from __future__ import annotations

import hashlib
import string

import pytest

from laitoxx.features.crypto.hash_tools.rainbow_table_generator import hash_function, reduce_function
from laitoxx.features.crypto.hash_tools.text_hasher import hash_text, text_hasher_tool


@pytest.mark.parametrize(
    ("algorithm", "expected"),
    [
        ("md5", "900150983cd24fb0d6963f7d28e17f72"),
        ("sha256", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    ],
)
def test_hash_text_known_vectors(algorithm, expected):
    assert hash_text("abc", algorithm) == expected


@pytest.mark.parametrize(("algorithm", "size"), [("shake_128", 32), ("shake_256", 64)])
def test_hash_text_supports_shake(algorithm, size):
    assert hash_text("abc", algorithm) == hashlib.new(algorithm, b"abc").hexdigest(size)


def test_hash_text_reports_unknown_algorithm():
    assert hash_text("abc", "nope") == "Unsupported hash algorithm: nope"


def test_every_available_algorithm_produces_hex():
    for algorithm in sorted(hashlib.algorithms_available):
        digest = hash_text("abc", algorithm)
        if digest.startswith("Unsupported"):
            continue
        int(digest, 16)


def test_text_hasher_tool_prints_result(capsys):
    text_hasher_tool({"text": "abc", "algorithm": " MD5 "})
    output = capsys.readouterr().out
    assert "Hashed Text: 900150983cd24fb0d6963f7d28e17f72" in output


def test_text_hasher_tool_rejects_empty_text(capsys):
    text_hasher_tool({"text": "", "algorithm": "md5"})
    assert "cannot be empty" in capsys.readouterr().out


def test_salted_hash_appends_salt():
    assert hash_function("pass", "md5", "salt") == hashlib.md5(b"passsalt").hexdigest()
    assert hash_function("pass", "md5") == hashlib.md5(b"pass").hexdigest()


def test_reduce_function_is_deterministic_and_bounded():
    digest = hashlib.sha256(b"seed").hexdigest()
    charset = string.ascii_lowercase
    first = reduce_function(digest, charset, 8, step=0)
    assert first == reduce_function(digest, charset, 8, step=0)
    assert len(first) == 8
    assert set(first) <= set(charset)
    assert first != reduce_function(digest, charset, 8, step=1)
