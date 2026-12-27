from __future__ import annotations

import base64
import hashlib
import io
import json
import zipfile
from email.message import EmailMessage
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from laitoxx.app.reporting import data_report
from laitoxx.core.localization.i18n import TRANSLATIONS
from laitoxx.features.osint.email_message import dkim, findings
from laitoxx.features.osint.email_message.attachments import describe_part
from laitoxx.features.osint.email_message.authentication import parse_results
from laitoxx.features.osint.email_message.links import extract_links
from laitoxx.features.osint.email_message.parser import MessageError, addresses, decode_text, organization
from laitoxx.features.osint.email_message.route import build_route, parse_received
from laitoxx.features.osint.email_message.service import analyze_file, analyze_message, clues
from laitoxx.shared.reports import render_html

# I use the published sample of RFC 8463, so the signature code is not tested only against itself.
RFC_KEY = "v=DKIM1; k=ed25519; p=11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo="
RFC_MESSAGE = b"""DKIM-Signature: v=1; a=ed25519-sha256; c=relaxed/relaxed;
 d=football.example.com; i=@football.example.com;
 q=dns/txt; s=brisbane; t=1528637909; h=from : to :
 subject : date : message-id : from : subject : date;
 bh=2jUSOH9NhtVGCQWNr9BrIAPreKQjO6Sn7XIkfJVOzv8=;
 b=/gCrinpcQOoIfuHNQIbq4pgh9kyIK3AQUdt9OdqQehSwhEIug4D11Bus
 Fa3bT3FY5OsU7ZbnKELq+eXdp1Q1Dw==
From: Joe SixPack <joe@football.example.com>
To: Suzie Q <suzie@shopping.example.net>
Subject: Is dinner ready?
Date: Fri, 11 Jul 2003 21:00:37 -0700 (PDT)
Message-ID: <20030712040037.46341.5F8J@football.example.com>

Hi.

We lost the game.  Are you hungry yet?

Joe.
"""

PHISHING = """Return-Path: <bounce@mailer.test>
Received: from mx.shop.test (mx.shop.test [8.8.4.4]) by mail.victim.test with ESMTPS id 3; Mon, 05 Oct 2026 10:00:09 +0000
Authentication-Results: mail.victim.test; spf=fail (not allowed) smtp.mailfrom=bounce@mailer.test;
 dkim=none; dmarc=fail (p=REJECT) header.from=bank.test
Authentication-Results: forged.test; dmarc=pass header.from=bank.test
Received: from [10.0.0.5] (unknown [8.8.8.8]) by mx.shop.test with SMTP id 1; Mon, 05 Oct 2026 13:00:01 +0300
From: "support@bank.test" <help@evil.test>
Reply-To: <collect@other.test>
To: Victim <victim@victim.test>
Subject: =?utf-8?B?0KHRgNC+0YfQvdC+?=
Date: Sat, 03 Oct 2026 08:00:00 +0000
MIME-Version: 1.0
Content-Type: text/html; charset=utf-8

<a href="http://login.evil.test/a">https://bank.test</a> <a href="http://8.8.8.8/x">open</a>
<form action="https://evil.test/post"></form><img src="https://pixel.test/i.gif" width="1" height="1">
"""


def codes(report):
    return {item["code"]: item["severity"] for item in report["findings"]}


def part(name, data):
    message = EmailMessage()
    message.set_content("text")
    message.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
    return list(message.iter_attachments())[0]


def archive(names, encrypted=False):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as target:
        for name in names:
            target.writestr(name, b"x")
    data = stream.getvalue()
    if encrypted:
        position = data.index(b"PK\x01\x02") + 8
        data = data[:position] + b"\x01" + data[position + 1:]
    return data


def test_phishing_letter_is_explained():
    report = analyze_message(PHISHING.encode())
    found = codes(report)
    assert report["subject"] == "\u0421\u0440\u043e\u0447\u043d\u043e"
    assert report["risk"] == "high" and report["sender_state"] == "failed"
    assert found["dmarc_fail"] == found["name_address"] == found["form"] == "high"
    assert found["spf_fail"] == found["reply_other"] == found["link_mismatch"] == found["link_ip_host"] == "medium"
    assert found["return_other"] == found["tracking"] == found["plain_hop"] == "info"
    assert found["date_shifted"] == "low"
    assert report["origin_ip"] == "8.8.8.8" and [hop["delay"] for hop in report["route"]] == [None, 8]
    # I expect the lower results to be ignored, because the sender could have added them.
    assert [item["result"] for item in report["authentication"]["results"]] == ["fail", "none", "fail"]
    assert report["authentication"]["confirmed"]


def test_clues_leave_out_the_recipient():
    values = {entity.value for entity in clues(analyze_message(PHISHING.encode()))}
    assert {"help@evil.test", "collect@other.test", "8.8.8.8", "http://login.evil.test/a"} <= values
    assert not any("victim" in value for value in values)


@pytest.mark.parametrize("line_end", [b"\n", b"\r\n"])
def test_published_signature_is_verified(monkeypatch, line_end):
    monkeypatch.setattr(dkim, "query_dns", lambda name, kind: [f'"{RFC_KEY}"'] if "brisbane._domainkey" in name else [])
    raw = RFC_MESSAGE.replace(b"\n", line_end)
    report = analyze_message(raw, check_dns=True)
    assert report["signatures"][0]["body"] == "match" and report["signatures"][0]["signature"] == "valid"
    assert report["sender_state"] == "confirmed" and report["dmarc_policy"] == "unknown"
    changed = analyze_message(raw.replace(b"We lost", b"We won"), check_dns=True)
    assert changed["signatures"][0]["signature"] == "invalid" and codes(changed)["body_changed"] == "medium"
    header = analyze_message(raw.replace(b"dinner ready", b"money ready"), check_dns=True)
    assert header["signatures"][0]["body"] == "match" and codes(header)["dkim_invalid"] == "medium"


@pytest.mark.parametrize("mode", ["simple/simple", "relaxed/simple", "simple/relaxed"])
def test_rsa_signature_with_every_canonical_form(monkeypatch, mode):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = base64.b64encode(key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)).decode()
    # I split the record in two strings, because long keys never fit into one DNS string.
    monkeypatch.setattr(dkim, "query_dns", lambda name, kind: [f'"v=DKIM1; k=rsa; p={public[:200]}" "{public[200:]}"'])
    header_mode, _, body_mode = mode.partition("/")
    letter = b"From: a@site.test\r\nSubject:  Two   spaces\r\n"
    body = b"Line  one \r\n\r\n\r\n"
    digest = base64.b64encode(hashlib.sha256(dkim.canonical_body(body, body_mode == "relaxed")).digest()).decode()
    field = f"DKIM-Signature: v=1; a=rsa-sha256; c={mode}; d=site.test; s=one; h=from:subject; bh={digest}; b=".encode()
    relaxed = header_mode == "relaxed"
    data = b"".join(dkim.canonical_header(line, relaxed) + b"\r\n" for line in letter.split(b"\r\n")[:2])
    signature = base64.b64encode(key.sign(data + dkim.canonical_header(field, relaxed), padding.PKCS1v15(), SHA256()))
    result = dkim.check_signatures(letter + field + signature + b"\r\n\r\n" + body, exact=True, check_dns=True)
    assert result[0]["signature"] == "valid"


@pytest.mark.parametrize(("records", "state"), [([], "no_key"), (["v=DKIM1; p="], "revoked"), (["v=DKIM1; p=%%%"], "unsupported")])
def test_unusable_keys(monkeypatch, records, state):
    monkeypatch.setattr(dkim, "query_dns", lambda name, kind: records)
    assert dkim.check_signatures(RFC_MESSAGE, exact=True, check_dns=True)[0]["signature"] == state


def test_no_network_without_consent(monkeypatch):
    monkeypatch.setattr(dkim, "query_dns", lambda *_: pytest.fail("unexpected DNS request"))
    report = analyze_message(RFC_MESSAGE)
    assert report["signatures"][0]["signature"] == "not_checked" and report["dmarc_policy"] == ""
    assert analyze_message(RFC_MESSAGE.decode())["signatures"][0]["body"] == "not_checked"


def test_dmarc_policy_distinguishes_absence_from_silence(monkeypatch):
    answers = {("_dmarc.site.test", "TXT"): ['"v=DMARC1; p=Reject"']}
    monkeypatch.setattr(dkim, "query_dns", lambda name, kind: answers.get((name, kind), []))
    assert dkim.dmarc_policy("mail.site.test", "site.test") == "reject"
    assert dkim.dmarc_policy("other.test", "other.test") == "unknown"
    answers["other.test", "NS"] = ["ns.other.test."]
    assert dkim.dmarc_policy("other.test", "other.test") == "missing"


def test_authentication_results_without_server_name():
    server, results = parse_results("spf=pass (sender IP is 8.8.8.8; ok) smtp.mailfrom=a.test; dkim=pass header.d=a.test;compauth=pass reason=100")
    assert server == "" and [(item["method"], item["domain"]) for item in results] == [("spf", "a.test"), ("dkim", "a.test"), ("compauth", "")]


def test_received_variants():
    google = parse_received("by 2002:a05:6402:1d0b:b0:1 with SMTP id x; Mon, 5 Oct 2026 03:00:00 -0700 (PDT)")
    assert google["ip"] == "" and google["protocol"] == "SMTP" and google["time"].startswith("2026-10-05T10:00")
    six = parse_received("from a.test (a.test [IPv6:2a00:1450:4864:20::1]) (using TLSv1.3) by b.test (Postfix) with ESMTPS id 1; broken")
    assert six["ip"] == "2a00:1450:4864:20::1" and six["public"] and six["by"] == "b.test" and six["encrypted"] and not six["time"]
    assert parse_received("from a.test (2603:10a6:20b::5) by b.test; x")["ip"] == "2603:10a6:20b::5"
    assert parse_received("from [8.8.8.8] (helo=a.test) by b.test; x")["ip"] == "8.8.8.8"
    hops = build_route(["by b.test; Mon, 5 Oct 2026 09:00:00 +0000", "by a.test; Mon, 5 Oct 2026 10:00:00 +0000"])
    assert hops[1]["delay"] == -3600


def test_links():
    page = (
        '<a href="java\nscript:alert(1)">x</a><a href="https://bank.test@evil.test/">y</a><a href="https://bit.ly/1">z</a>'
        '<a href="https://xn--80ak6aa92e.com/">apple.com</a><a href="https://news.site.test/1">www.site.test</a><a href="http://[bad">q</a>'
        '<a href="https://eur01.safelinks.protection.outlook.com/?url=https%3A%2F%2Freal.test%2Fa&data=1">w</a><a href="mailto:a@b.test">m</a>'
    )
    result = {item["url"]: item["flags"] for item in extract_links("see http://plain.test/a.", page)["items"]}
    assert result["javascript:alert(1)"] == ["script"] and result["https://bank.test@evil.test/"] == ["userinfo"]
    assert result["https://bit.ly/1"] == ["shortener"] and result["https://xn--80ak6aa92e.com/"] == ["punycode", "mismatch"]
    assert result["https://news.site.test/1"] == result["https://real.test/a"] == result["http://plain.test/a"] == []
    assert not any(url.startswith("mailto") for url in result)


@pytest.mark.parametrize(("name", "data", "flags"), [
    ("invoice.pdf.exe", b"x", {"program", "double_extension"}),
    ("photo\u202egpj.scr", b"x", {"program", "hidden_direction"}),
    ("report.pdf", b"MZ\x90", {"disguised"}),
    ("report.pdf", b"%PDF-1.7", set()),
    ("sheet.xlsm", b"x", {"macros"}),
    ("sheet.docx", archive(["[Content_Types].xml", "word/vbaProject.bin"]), {"macros"}),
    ("files.zip", archive(["a/run.js"]), {"program_inside"}),
    ("files.zip", archive(["a.txt"], encrypted=True), {"encrypted"}),
    ("files.zip", b"PK broken", set()),
    ("login.html", b"<html>", {"page"}),
])
def test_attachments(name, data, flags):
    entry = describe_part(part(name, data), 1)
    assert set(entry["flags"]) == flags and entry["sha256"] == hashlib.sha256(data).hexdigest()


def test_forwarded_letter_stays_one_attachment():
    inner = EmailMessage()
    inner["Subject"] = "Inner"
    inner.set_content("http://inner.test/a")
    outer = EmailMessage()
    outer["From"], outer["Subject"] = "a@site.test", "Outer"
    outer.set_content("See below")
    outer.add_attachment(inner)
    report = analyze_message(outer.as_bytes())
    assert [entry["type"] for entry in report["attachments"]] == ["message/rfc822"] and report["links"] == []


@pytest.mark.parametrize(("source", "code"), [
    ("just some text", "not_email"), ("", "not_email"), (b"\xd0\xcf\x11\xe0\xa1\xb1", "outlook"), (b"x" * (40 * 1024 * 1024 + 1), "too_large"),
])
def test_wrong_input(source, code):
    try:
        analyze_message(source)
    except MessageError as error:
        assert error.code == code
    else:
        raise AssertionError(code)
    assert all(f"em_error_{code}" in catalog for catalog in TRANSLATIONS.values())


def test_damaged_headers_do_not_break_analysis():
    raw = (
        b"From sender@x Mon Oct  5 10:00:00 2026\nFrom: =?bad-charset?B?0KE=?= <a@site.test>\nSubject: \xcf\xf0\xe8\xe2\xe5\xf2\n"
        b"Received: ;;;(((\nReceived: from\nDate: not a date\nContent-Type: multipart/mixed\nDKIM-Signature: broken\n\nbody"
    )
    report = analyze_message(raw)
    assert report["subject"] == "\u041f\u0440\u0438\u0432\u0435\u0442" and report["sender"]["address"] == "a@site.test"
    assert len(report["route"]) == 2 and report["date"] == ""
    json.dumps(report)


def test_names_and_domains():
    assert addresses(['=?utf-8?Q?a=40bank.test=2C?= <b@evil.test>']) == [{"name": "a@bank.test,", "address": "b@evil.test"}]
    assert decode_text("=?utf-8?Q?a?=\r\n =?utf-8?Q?b?=") == "ab"
    assert organization("mail.shop.co.uk") == "shop.co.uk" and organization("a.b.site.test") == "site.test"


def test_report_and_translations(tmp_path: Path):
    path = tmp_path / "letter.eml"
    path.write_bytes(PHISHING.encode())
    report = analyze_file(path)
    markup = render_html(data_report("email_message", report))
    assert "letter.eml" in markup and "login.evil.test" in markup and 'href="http://login.evil.test' not in markup
    for code in findings.MESSAGES:
        assert all(f"em_{kind}_{code}" in catalog for catalog in TRANSLATIONS.values() for kind in "fa")
