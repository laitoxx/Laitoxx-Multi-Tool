from __future__ import annotations

import asyncio
import time

import pytest

from laitoxx.features.web_audit import cms_audit, tech_detector, web_security_tools


class FakeCorsResponse:
    def __init__(self, headers):
        self.headers = headers

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


class FakeCorsSession(FakeCorsResponse):
    def __init__(self, reply):
        super().__init__({})
        self.reply = reply

    def options(self, _url, headers, **_kwargs):
        return FakeCorsResponse(self.reply(headers["Origin"]))


def run_cors(monkeypatch, reply):
    monkeypatch.setattr(web_security_tools, "_make_session", lambda: FakeCorsSession(reply))
    asyncio.run(web_security_tools._check_cors_async("https://example.org"))


def test_null_origin_without_credentials_is_a_failure(monkeypatch, console):
    run_cors(monkeypatch, lambda origin: {"Access-Control-Allow-Origin": "null"} if origin == "null" else {})
    output = console()
    assert "[x] ACAO: null accepted" in output
    assert "No CORS misconfigurations" not in output


def test_null_origin_with_credentials_stays_critical(monkeypatch, console):
    headers = {"Access-Control-Allow-Origin": "null", "Access-Control-Allow-Credentials": "true"}
    run_cors(monkeypatch, lambda origin: headers if origin == "null" else {})
    assert "CRITICAL: ACAO reflects 'null'" in console()


def detected_wafs(headers=(), body="", cookies=()):
    return [name for name, check in tech_detector.WAF_SIGNATURES.items() if check(set(headers), body, list(cookies))]


def test_waf_signatures():
    assert detected_wafs(headers={"cf-ray", "cf-cache-status"}) == []
    assert detected_wafs(headers={"cf-ray", "cf-mitigated"}) == ["Cloudflare WAF"]
    assert detected_wafs(cookies=["bigipserverpool_web"]) == ["F5 BIG-IP"]
    assert detected_wafs(headers={"x-sucuri-id"}) == ["Sucuri"]


HTML = b"<!DOCTYPE html><html><head><title>Shop</title></head><body>DB_NAME=x\nname: y</body></html>"


def test_html_detection_skips_leading_comments():
    assert cms_audit._is_html("\n<!-- a --> <!-- b -->\n<HTML lang='en'>")
    assert not cms_audit._is_html("<!-- unterminated <html>")
    assert not cms_audit._is_html("<!-- a -->APP_NAME=demo")


def test_html_detection_is_fast_on_repeated_comments():
    started = time.perf_counter()
    assert not cms_audit._is_exposed(".env", b"<!--" + b"--><!--" * 9000)
    assert time.perf_counter() - started < 2


@pytest.mark.parametrize("path", sorted(cms_audit._SENSITIVE_PATHS))
@pytest.mark.parametrize("body", [b"", HTML, b"Not Found", b"Error: page not found"])
def test_soft_404_is_not_an_exposure(path, body):
    assert not cms_audit._is_exposed(path, body)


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
    assert cms_audit._is_exposed(path, body)
