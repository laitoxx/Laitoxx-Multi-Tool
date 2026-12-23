from __future__ import annotations

import pytest

from laitoxx.features.osint.email_message.brands import claimed, imitated
from laitoxx.features.osint.email_message.findings import describe
from laitoxx.features.osint.email_message.service import analyze_message


@pytest.mark.parametrize("case", [
    ("paypa1-secure.example", ("paypal", "lookalike")), ("mail.paypa1.com", ("paypal", "lookalike")),
    ("rnicrosoft.com", ("microsoft", "lookalike")), ("gooogle.com", ("google", "lookalike")), ("faceb00k.com", ("facebook", "lookalike")),
    ("b1nance.com", ("binance", "lookalike")), ("app1e.com", ("apple", "lookalike")),
    ("paypal-login.com", ("paypal", "brand")), ("paypal.com.evil.net", ("paypal", "brand")), ("apple-support.net", ("apple", "brand")),
])
def test_imitations(case):
    domain, expected = case
    assert imitated(domain) == expected


@pytest.mark.parametrize("domain", [
    "paypal.com", "mail.paypal.com", "paypal.co.uk", "amazon.de", "email.apple.com", "accounts.google.com", "facebookmail.com",
    "apple-tree.com", "steam-cleaning.com", "finance.com", "discard.org", "github.company.com", "goo.gl", "example.com", "", "localhost",
    "office365.com", "192.0.2.1",
])
def test_ordinary_domains(domain):
    assert imitated(domain) == ("", "")


def test_sender_names():
    assert claimed("PayPal Security Department", "evil.example") == "paypal"
    assert claimed("Apple Support", "evil.example") == "apple"
    assert claimed("Служба безопасности Sberbank", "evil.example") == "sberbank"
    for name, domain in (("PayPal", "mail.paypal.com"), ("Apple Tree Cafe", "cafe.example"), ("Ann via GitHub", "list.example"),
                         ("Instagram", "facebookmail.com"), ("", "evil.example")):
        assert claimed(name, domain) == ""


def test_report():
    source = ("From: \"PayPal\" <support@paypa1-secure.example>\nTo: bob@example.com\nSubject: Verify\nDate: Mon, 1 Jan 2024 10:00:00 +0000\n\n"
              "Open http://paypal.com.evil.example/login or https://www.paypal.com/help")
    report = analyze_message(source)
    found = {item["code"]: item for item in report["findings"]}
    assert report["risk"] == "high" and {"sender_lookalike", "link_brand"} <= set(found) and "name_brand" not in found
    assert describe(found["sender_lookalike"])[0] == "The sender domain imitates paypal: paypa1-secure.example"
    assert [link["flags"] for link in report["links"]] == [["brand"], []]
