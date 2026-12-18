from __future__ import annotations

import pytest

from laitoxx.features.utilities.text_cipher_engine.registry import HANDLERS, SPEC_BY_ID, SPECS, transform


def test_registry_is_consistent():
    identifiers = [spec.identifier for spec in SPECS]
    assert len(identifiers) == len(set(identifiers)) == 86
    assert set(identifiers) <= set(HANDLERS)
    assert all(SPEC_BY_ID[identifier].identifier == identifier for identifier in identifiers)


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError, match="Unknown mode"):
        transform("no_such_mode", "encode", "x")


@pytest.mark.parametrize(
    ("mode", "options", "plain", "encoded"),
    [
        ("caesar", {"shift": 3}, "Hello, World!", "Khoor, Zruog!"),
        ("caesar", {"shift": -1}, "abc", "zab"),
        ("rot13", {}, "Hello", "Uryyb"),
        ("rot18", {}, "Hello 123", "Uryyb 678"),
        ("rot47", {}, "Hello", "w6==@"),
        ("atbash", {}, "Hello", "Svool"),
        ("affine", {"a": 5, "b": 8}, "AFFINE CIPHER", "IHHWVC SWFRCP"),
        ("vigenere", {"key": "LEMON"}, "ATTACKATDAWN", "LXFOPVEFRNHR"),
        ("base64", {"encoding": "utf-8"}, "Hello", "SGVsbG8="),
        ("morse", {}, "SOS", "... --- ..."),
        ("roman", {}, "1994", "MCMXCIV"),
        ("sha256", {}, "abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    ],
)
def test_known_vectors(mode, options, plain, encoded):
    assert transform(mode, "encode", plain, options) == encoded


@pytest.mark.parametrize(
    ("mode", "options", "sample"),
    [
        ("affine", {"a": 7, "b": 3}, "Mixed Case, with punctuation!"),
        ("vigenere", {"key": "key"}, "Mixed Case, with punctuation!"),
        ("rail_fence", {"rails": 4}, "WEAREDISCOVEREDFLEEATONCE"),
        ("scytale", {"columns": 3}, "SCYTALE CIPHER TEXT"),
        ("unicode_escape", {}, "Hello, \u043c\u0438\u0440"),
        ("hex", {"encoding": "utf-8"}, "\u043f\u0440\u0438\u0432\u0435\u0442"),
    ],
)
def test_round_trips(mode, options, sample):
    assert transform(mode, "decode", transform(mode, "encode", sample, options), options) == sample


@pytest.mark.parametrize("a", [2, 13, 26])
def test_affine_requires_coprime_key(a):
    with pytest.raises(ValueError, match="coprime"):
        transform("affine", "encode", "abc", {"a": a, "b": 1})


def test_vigenere_requires_letters_in_key():
    with pytest.raises(ValueError, match="A-Z"):
        transform("vigenere", "encode", "abc", {"key": "123"})


def test_action_is_case_insensitive():
    assert transform("base64", "DECODE", "SGVsbG8=", {"encoding": "utf-8"}) == "Hello"
