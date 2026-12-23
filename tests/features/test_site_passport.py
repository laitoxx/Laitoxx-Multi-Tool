from __future__ import annotations

import json
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from laitoxx.app.reporting import data_report
from laitoxx.features.web_audit.site_passport import exposure, findings, history, page, probes, service, technologies
from laitoxx.features.web_audit.site_passport.transport import Reply, is_untrusted, normalize_url, same_site
from laitoxx.shared.execution import JobControl, OperationCancelled
from laitoxx.shared.reports import render_html

ROOT = Path(__file__).resolve().parents[2]
HTML = b"<!DOCTYPE html><html><head><title>Shop</title></head><body>DB_NAME=x\nname: y</body></html>"


class FakeClient:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def get(self, url, *, limit=65536, follow=False, headers=None):
        self.calls.append(url)
        reply = self.answer(url, headers or {})
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_address_normalization():
    assert normalize_url(" Example.org ") == ("https://example.org/", False)
    assert normalize_url("http://user:secret@example.org:8080/a?b=1#c") == ("http://example.org:8080/a?b=1", True)
    for value in ("", "ftp://example.org", "https://", "https://a b/", "https://example.org:99999/"):
        with pytest.raises(ValueError):
            normalize_url(value)
    assert same_site("https://www.example.org/", "http://shop.example.org/")
    assert not same_site("https://example.org/", "https://badexample.org/")


def test_untrusted_certificate_is_found_by_type():
    nested = requests.exceptions.SSLError(requests.packages.urllib3.exceptions.SSLError(ssl.SSLCertVerificationError("x")))
    assert is_untrusted(nested)
    assert not is_untrusted(requests.exceptions.SSLError("handshake failure"))


def test_page_parsing_and_charset():
    markup = page.decode_body('<meta charset="windows-1251"><title>Привет</title>'.encode("cp1251"), "text/html")
    assert page.parse_page(markup).title == "Привет"
    parsed = page.parse_page(
        "<title>One</title><svg><title>Two</title></svg><script src='http://a.test/x.js'></script>"
        "<img src='http://a.test/i.png'><a href='http://a.test/'>link</a><link rel='canonical' href='http://a.test/c'>"
    )
    assert parsed.title == "One"
    assert parsed.insecure_assets("https://b.test/") == (["http://a.test/x.js"], ["http://a.test/i.png"])


def detect(markup="", headers=None, cookies=(), status=200):
    items = technologies.detect_technologies(headers or {}, list(cookies), page.parse_page(markup), markup, status)
    return {item["name"]: item["version"] for item in items}


def test_technology_detection():
    assert detect("<script src='/js/jquery-3.7.1.min.js'></script>") == {"jQuery": "3.7.1"}
    assert detect("<meta name='generator' content='WordPress 6.5.2'><img src='/wp-content/a.png'>") == {"WordPress": "6.5.2"}
    assert detect(headers={"server": "nginx/1.25.3"}) == {"nginx": "1.25.3"}
    assert detect("<p>We moved from Drupal and React, see squarespace.com</p><script src='/reactive.js'></script>") == {}


def test_server_header_does_not_repeat_a_known_product():
    items = technologies.detect_technologies(
        {"server": "cloudflare", "cf-ray": "1", "x-powered-by": "Express"}, [], page.parse_page(""), "", 200
    )
    assert [(item["name"], item["category"]) for item in items] == [("Cloudflare", "cdn"), ("Express", "platform")]
    items = technologies.detect_technologies({"server": "ddos-guard"}, [], page.parse_page(""), "", 200)
    assert [(item["name"], item["category"]) for item in items] == [("DDoS-Guard", "waf")]


def test_firewall_signatures():
    assert "Cloudflare WAF" not in detect(headers={"cf-ray": "1"})
    assert "Cloudflare WAF" in detect(headers={"cf-ray": "1", "cf-mitigated": "challenge"})
    assert "F5 BIG-IP" in detect(cookies=["bigipserverpool_web"])
    assert "Wordfence" in detect("Blocked by Wordfence", status=403)
    assert "Wordfence" not in detect("An article about Wordfence")


def test_html_detection_skips_leading_comments():
    assert exposure.is_html("\n<!-- a --> <!-- b -->\n<HTML lang='en'>")
    assert not exposure.is_html("<!-- unterminated <html>")
    assert not exposure.is_html("<!-- a -->APP_NAME=demo")


# I name the cases because pytest exports the test id to an environment variable, and Windows limits its length.
@pytest.mark.parametrize(
    "body",
    [b"<!--" + b"--><!--" * 9000, b"\n" * 65536, b" " * 65536],
    ids=["comments", "newlines", "spaces"],
)
def test_file_check_is_fast_on_hostile_content(body):
    started = time.perf_counter()
    assert not any(exposure.is_exposed(path, body) for path in exposure.SENSITIVE_PATHS)
    assert time.perf_counter() - started < 10


@pytest.mark.parametrize("path", sorted(exposure.SENSITIVE_PATHS))
@pytest.mark.parametrize("body", [b"", HTML, b"Not Found", b"Error: page not found"])
def test_soft_404_is_not_an_exposure(path, body):
    assert not exposure.is_exposed(path, body)


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (".git/HEAD", b"ref: refs/heads/main\n"),
        (".git/config", b"[core]\n\tbare = false\n"),
        (".env", b"# settings\nAPP_NAME=demo\n"),
        (".htaccess", b"RewriteEngine On\n"),
        ("phpinfo.php", b"<!DOCTYPE html><html><head><title>PHP 8.3 - phpinfo()</title></head></html>"),
        ("wp-config.php.bak", b"\xef\xbb\xbf<?php\ndefine('DB_NAME', 'demo');"),
        ("database.yml", b"production:\n  adapter: mysql2\n"),
        ("Gemfile", b"source 'https://rubygems.org'\n"),
        ("composer.json", b'{"require": {"php": ">=8.1"}}'),
        ("package.json", b'{\n  "name": "demo"\n}'),
        (".DS_Store", b"\x00\x00\x00\x01Bud1\x00"),
        ("dump.sql", b"-- MySQL dump 10.13\nCREATE TABLE users (id INT);"),
        ("config/secrets.yml", b"production:\n  secret_key_base: demo\n"),
    ],
)
def test_real_file_contents_are_reported(path, body):
    assert exposure.is_exposed(path, body)


def test_unfinished_file_check_keeps_partial_result():
    def answer(url, _headers):
        return Reply(url, 200, body=b"ref: refs/heads/main\n") if url.endswith("HEAD") else requests.ConnectionError("x")

    client = FakeClient(answer)
    with pytest.raises(probes.ProbeError) as error:
        probes.probe_files(client, "https://a.test", lambda: None)
    assert error.value.partial == [{"path": ".git/HEAD", "severity": "critical"}]
    assert len(client.calls) == 4


def cors(reply):
    client = FakeClient(lambda url, headers: Reply(url, 200, headers=reply(headers["Origin"])))
    return [(issue["kind"], issue["credentials"]) for issue in probes.probe_cors(client, "https://a.test/")]


def test_cors_probe():
    assert cors(lambda origin: {}) == []
    assert cors(lambda origin: {"access-control-allow-origin": "*"}) == [("wildcard", False)]
    assert cors(lambda origin: {"access-control-allow-origin": "null"} if origin == "null" else {}) == [("null", False)]
    reflected = cors(lambda origin: {"access-control-allow-origin": origin, "access-control-allow-credentials": "true"})
    assert reflected == [("reflected", True), ("null", True)]


def test_open_redirect_probe_names_the_parameter():
    def answer(url, _headers):
        query = parse_qs(urlsplit(url).query)
        assert query["id"] == ["7"]
        return Reply(url, 302, headers={"location": query["next"][0]}) if "next" in query else Reply(url, 200)

    client = FakeClient(answer)
    assert probes.probe_open_redirect(client, "https://a.test/?id=7", lambda: None) == ["next"]
    assert len(client.calls) == 3 + 7


def test_redirect_to_own_login_page_is_safe():
    location = f"/login?next={probes.FOREIGN_ORIGIN}/"
    client = FakeClient(lambda url, _headers: Reply(url, 302, headers={"location": location}))
    assert probes.probe_open_redirect(client, "https://a.test/", lambda: None) == []


def test_empty_disallow_does_not_take_the_next_line():
    def answer(url, _headers):
        body = b"User-agent: *\nDisallow:\nSitemap: https://a.test/map.xml\n" if url.endswith("robots.txt") else HTML
        return Reply(url, 200, body=body)

    result = probes.probe_public_files(FakeClient(answer), "https://a.test")
    assert result["robots"] and result["disallowed"] == [] and not result["security_txt"] and not result["sitemap"]


def test_robots_rules_name_the_robots_they_apply_to():
    robots = (
        "User-agent: *\nContent-Signal: search=yes\nAllow: /\nDisallow: /admin # private\n\n"
        "User-agent: BotA\nUser-agent: BotB\nDisallow: /\nUser-agent: BotC\nDisallow: /\nDisallow: /admin\n"
        "User-agent: BotD\nDisallow: /\nUser-agent: BotE\nDisallow: /tmp\n"
    )
    assert probes._disallowed(robots) == ["/admin", "/ (BotA, BotB, BotC, +1)", "/tmp (BotE)"]
    assert probes._disallowed("User-agent: *\nDisallow: /") == ["/"]
    assert probes._disallowed("User-agent: *\nDisallow:\nUser-agent: BotA\nDisallow: /a") == ["/a (BotA)"]


def test_letter_case_of_a_technology_is_not_a_change():
    run = {"collected_at": "", "score": 1, "checked": ["response"], "findings": [], "facts": {}}
    old = {**run, "technologies": {"cloudflare": "", "Cloudflare": "", "nginx": ""}}
    new = {**run, "technologies": {"Cloudflare": "", "Express": ""}}
    assert [item["what"] for item in history.compare(old, new)["changes"]] == ["Express", "nginx"]


def passport(**changes):
    result = service._empty("https://a.test/", True)
    result["response"] = {
        "status": 200, "reason": "OK", "final_url": "https://a.test/", "elapsed_ms": 5, "title": "", "redirects": [],
        "mixed_active": [], "mixed_passive": [],
        "headers": {
            "strict-transport-security": "max-age=31536000", "content-security-policy": "default-src 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "permissions-policy": "camera=()",
        },
    }
    result["checked"] = ["response", "tls", "files"]
    result.update(changes)
    result["findings"] = findings.evaluate(result)
    result["score"], result["grade"] = findings.rate(result["findings"])
    return result


def codes(result):
    return {item["code"] for item in result["findings"]}


def test_rating():
    assert (passport()["score"], passport()["grade"]) == (100, "A")
    leaked = passport(exposed_files=[{"path": ".env", "severity": "critical"}])
    assert leaked["grade"] == "F" and codes(leaked) == {"file_exposed"}
    assert passport(untrusted_certificate=True, response={})["grade"] == "F"
    assert passport(tls={"days_left": 3})["findings"][0]["severity"] == "high"


def test_cookie_flags():
    lines = ["PHPSESSID=secret; path=/", "theme=dark; SECURE", "csrftoken=x; Secure"]
    cookies = [findings.parse_cookie(line) for line in lines]
    assert "secret" not in json.dumps(cookies)
    result = passport(cookies=cookies)
    assert [(item["code"], item["subject"]) for item in result["findings"]] == [
        ("cookie_insecure", "PHPSESSID"), ("cookie_readable", "PHPSESSID"),
    ]


def test_history_comparison(tmp_path):
    before = history.snapshot(passport(exposed_files=[{"path": ".env", "severity": "critical"}]))
    current = passport(technologies=[{"name": "nginx", "version": "1.2"}])
    after = history.snapshot(current)
    result = history.compare(before, after)
    assert [item["code"] for item in result["resolved"]] == ["file_exposed"]
    assert result["added"] == [] and result["score_change"] == 100 - before["score"]
    assert result["changes"] == [{"what": "nginx", "before": "", "after": "1.2"}]
    after["checked"] = ["response", "tls"]
    assert history.compare(before, after)["resolved"] == []
    for _ in range(25):
        history.save_run("https://a.test/", after, tmp_path)
    assert len(history.load_runs("http://a.test", tmp_path)) == 20
    next(tmp_path.glob("*.json")).write_text("broken", encoding="utf-8")
    assert history.load_runs("https://a.test/", tmp_path) == []


def test_nonce_is_not_a_change():
    runs = []
    for nonce in ("abc", "def"):
        item = passport()
        item["response"]["headers"]["content-security-policy"] = f"script-src 'nonce-{nonce}'"
        runs.append(history.snapshot(item))
    assert history.compare(*runs)["changes"] == []


def test_every_finding_is_translated():
    for language in ("en", "ru", "uk", "tr"):
        catalog = json.loads((ROOT / f"src/laitoxx/core/translations/{language}.json").read_text(encoding="utf-8"))
        for code, texts in findings.MESSAGES.items():
            translated = (catalog[f"sp_f_{code}"], catalog[f"sp_a_{code}"])
            assert language != "en" or translated == texts


class Site(BaseHTTPRequestHandler):
    leak = True

    def do_GET(self):
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        if parts.path == "/.env" and Site.leak:
            return self._send(200, b"APP_KEY=demo\n", "text/plain")
        if parts.path == "/" and "next" in query:
            return self._send(302, b"", "text/html", Location=query["next"][0])
        if parts.path == "/":
            markup = b"<title>Demo</title><script src='/wp-includes/js/jquery/jquery.min.js'></script>"
            return self._send(200, markup, "text/html", **{"Set-Cookie": "PHPSESSID=private-value; HttpOnly"})
        if parts.path == "/feed/":
            return self._send(200, b"<generator>https://wordpress.org/?v=6.5.2</generator>", "text/xml")
        return self._send(200, HTML, "text/html")

    def _send(self, status, body, content_type, **headers):
        self.send_response(status)
        for name, value in {"Content-Type": content_type, "Content-Length": str(len(body)), **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return


@pytest.fixture
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    server.server_close()


def test_full_run_and_repeat(site, tmp_path, monkeypatch):
    events = []
    first = service.collect_site_passport(site, history_dir=tmp_path, progress=events.append)
    assert first["errors"] == {} and first["comparison"] is None
    assert {"no_https", "file_exposed", "open_redirect", "security_txt_missing"} <= codes(first)
    assert {item["name"]: item["version"] for item in first["technologies"]}["WordPress"] == "6.5.2"
    assert first["grade"] == "F" and events[-1].completed == events[-1].total
    assert "private-value" not in json.dumps(first)
    monkeypatch.setattr(Site, "leak", False)
    second = service.collect_site_passport(site, history_dir=tmp_path)
    assert [item["code"] for item in second["comparison"]["resolved"]] == ["file_exposed"]
    assert second["comparison"]["score_change"] > 0 and len(second["history"]) == 2
    markup = render_html(data_report("site_passport", second))
    assert "A private file is public: /.env" in markup
    basic = service.collect_site_passport(site, deep=False, history_dir=tmp_path)
    assert basic["comparison"]["resolved"] == [] and not basic["comparison"]["same_checks"]


def test_cancel_and_connection_failure(site, tmp_path):
    control = JobControl()
    control.cancel()
    with pytest.raises(OperationCancelled):
        service.collect_site_passport(site, control=control, history_dir=tmp_path)
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(ConnectionError):
        service.collect_site_passport("http://127.0.0.1:1/", history_dir=tmp_path)
