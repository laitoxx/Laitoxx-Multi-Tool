from __future__ import annotations

import pytest

from laitoxx.features.utilities.ioc_extractor import Entity, extract_entities, refang


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("hxxps://evil[.]com/x", "https://evil.com/x"),
        ("hXXp[:]//host(.)org", "http://host.org"),
        ("user[at]mail(dot)org", "user@mail.org"),
        ("plain text", "plain text"),
        (None, ""),
    ],
)
def test_refang(text, expected):
    assert refang(text) == expected


def _kinds(entities, kind):
    return [entity.value for entity in entities if entity.kind == kind]


def test_mixed_report_is_extracted():
    text = (
        "Contact admin@Example.org, payload at hxxps://evil[.]com/drop. Beacon 8.8.8.8 "
        "exploits CVE-2021-44228; sample d41d8cd98f00b204e9800998ecf8427e, owner @analyst_1."
    )
    entities = set(extract_entities(text))
    assert {
        Entity("email", "admin@example.org"),
        Entity("domain", "example.org"),
        Entity("url", "https://evil.com/drop"),
        Entity("domain", "evil.com"),
        Entity("ip", "8.8.8.8"),
        Entity("cve", "CVE-2021-44228"),
        Entity("hash", "d41d8cd98f00b204e9800998ecf8427e"),
        Entity("username", "@analyst_1"),
    } <= entities


def test_url_with_ip_host_yields_ip():
    assert Entity("ip", "203.0.113.7") in extract_entities("http://203.0.113.7:8080/panel")


def test_invalid_ip_and_digit_hash_are_ignored():
    entities = extract_entities("999.1.1.1 12345678901234567890123456789012")
    assert _kinds(entities, "ip") == []
    assert _kinds(entities, "hash") == []


def test_ipv6_is_normalized():
    assert Entity("ip", "2001:db8::1") in extract_entities("peer 2001:DB8:0::1 connected")


@pytest.mark.parametrize(
    "address",
    ["1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"],
)
def test_valid_bitcoin_addresses(address):
    assert _kinds(extract_entities(f"pay {address} now"), "btc") == [address]


def test_bitcoin_checksum_is_verified():
    assert _kinds(extract_entities("pay 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb now"), "btc") == []


NANO = "nano_3t6k35gi95xu6tergt6p69ck76ogmitsa8mnijtpxm9fkcm736xtoncuohr3"


@pytest.mark.parametrize(
    "address",
    [NANO, "xrb_1111111111111111111111111111111111111111111111111111hifc8npp"],
)
def test_valid_nano_addresses(address):
    assert _kinds(extract_entities(f"send XNO to {address} now"), "xno") == [address]


@pytest.mark.parametrize(
    "text",
    [NANO[:-1] + "1", NANO[:-1], NANO + "3", "ban_" + NANO[5:]],
)
def test_nano_checksum_and_shape_are_verified(text):
    assert _kinds(extract_entities(f"send XNO to {text} now"), "xno") == []


def test_file_names_are_not_domains():
    entities = extract_entities("open invoice.pdf from the share")
    assert Entity("file", "invoice.pdf") in entities
    assert "invoice.pdf" not in _kinds(entities, "domain")


def test_results_are_deduplicated_in_order():
    entities = extract_entities("8.8.8.8 then 1.1.1.1 and 8.8.8.8 again")
    assert _kinds(entities, "ip") == ["8.8.8.8", "1.1.1.1"]


def test_graph_types():
    assert Entity("cve", "CVE-2020-0001").graph_type == "Vulnerability"
    assert Entity("ip", "1.1.1.1").graph_type == "IP"
    assert Entity("unknown", "x").graph_type == "Custom"
