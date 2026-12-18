from __future__ import annotations

import pytest

from laitoxx.shared import identifiers


@pytest.mark.parametrize(
    ("value", "expected"),
    [("@User", "user"), ("  Name  ", "name"), ("two words", ""), ("a/b", ""), ("x@y", ""), ("", "")],
)
def test_handle(value, expected):
    assert identifiers.handle(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://Example.COM./path", "example.com"),
        ("example.org", "example.org"),
        ("b\u00fccher.de", "xn--bcher-kva.de"),
        ("user@host.com", ""),
        ("a..b", ""),
        ("under_score.com", ""),
        (123, ""),
    ],
)
def test_hostname(value, expected):
    assert identifiers.hostname(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("http://Example.com:80/path/?utm_source=x&b=2&a=1&fbclid=z", "https://example.com/path?a=1&b=2"),
        ("https://example.com", "https://example.com/"),
        ("https://example.com:8443/a", "https://example.com:8443/a"),
        ("ftp://example.com/", ""),
        ("https://user@example.com/", ""),
        ("not a url", ""),
    ],
)
def test_web_url(value, expected):
    assert identifiers.web_url(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("John@Example.COM", "John@example.com"),
        ("missing-at", ""),
        ("a b@example.com", ""),
        ("a@example.com/path", ""),
        ("@example.com", ""),
    ],
)
def test_email(value, expected):
    assert identifiers.email(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [("+1 (555) 123-4567", "+15551234567"), ("5551234567", ""), ("+0123456789", ""), ("+12", "")],
)
def test_phone(value, expected):
    assert identifiers.phone(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(" 192.168.0.1 ", "192.168.0.1"), ("2001:DB8::1", "2001:db8::1"), ("999.1.1.1", ""), ("host", "")],
)
def test_ip_address(value, expected):
    assert identifiers.ip_address(value) == expected


@pytest.mark.parametrize(
    "raw",
    ["0:" + "ab" * 32, "-1:" + "00" * 32],
)
@pytest.mark.parametrize("bounceable", [True, False])
def test_ton_friendly_round_trip(raw, bounceable):
    friendly = identifiers.ton_friendly(raw, bounceable=bounceable)
    assert len(friendly) == 48
    assert identifiers.ton_address(friendly) == raw


def test_ton_address_normalizes_raw_form():
    assert identifiers.ton_address("0:" + "AB" * 32) == "0:" + "ab" * 32


def test_ton_address_rejects_bad_checksum():
    friendly = identifiers.ton_friendly("0:" + "ab" * 32)
    corrupted = friendly[:-1] + ("A" if friendly[-1] != "A" else "B")
    assert identifiers.ton_address(corrupted) == ""
    assert identifiers.ton_friendly("garbage") == ""


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/Octocat", "octocat"),
        ("https://www.github.com/octocat/", "octocat"),
        ("https://github.com/octocat/repo", ""),
        ("https://www.reddit.com/user/Spez/", "spez"),
        ("https://reddit.com/r/python", ""),
        ("https://example.com/someone", ""),
    ],
)
def test_profile_handle(url, expected):
    assert identifiers.profile_handle(url) == expected
