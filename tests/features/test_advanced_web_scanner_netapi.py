from __future__ import annotations

import pytest
from requests import HTTPError, Response, Timeout

from laitoxx.features.osint.advanced_web_scanner import provider_api, provider_common
from laitoxx.features.osint.advanced_web_scanner.catalog import BY_ID
from laitoxx.features.osint.advanced_web_scanner.options import ScanOptions
from laitoxx.features.osint.advanced_web_scanner.provider import netapi as module

LISTED = {
    "listed_now": True,
    "listed_ever": True,
    "first_seen": "2026-12-18",
    "last_seen": "2026-12-19 15:54:54 UTC",
    "block_reason": "NetAPI network sensors: service exploit",
}


@pytest.fixture
def lookup(monkeypatch):
    calls = []

    def run(answer, ip="1.0.211.194", cached=False):
        def fake(namespace, query, url, **options):
            calls.append((namespace, query, url, options.get("params")))
            if isinstance(answer, Exception):
                raise answer
            return answer, cached

        monkeypatch.setattr(module, "_cached_json", fake)
        return provider_api.netapi(ip), calls

    return run


def test_listed_address_keeps_reason_and_dates(lookup):
    result, calls = lookup(LISTED)
    assert calls == [
        (
            "netapi",
            "1.0.211.194",
            "https://netapi.com/api-json/",
            {"method": "compromised-check", "value": "1.0.211.194"},
        )
    ]
    assert (result.name, result.status) == ("NetAPI", "ok")
    assert result.data == {
        "listing": "listed now",
        "reason": "NetAPI network sensors: service exploit",
        "first_seen": "2026-12-18",
        "last_seen": "2026-12-19 15:54:54 UTC",
    }


def test_past_listing_is_not_shown_as_current(lookup):
    result, _ = lookup({**LISTED, "listed_now": False}, cached=True)
    assert result.status == "cached"
    assert result.data["listing"] == "listed in the past, not in the current list"


def test_unlisted_address_is_not_called_safe(lookup):
    result, _ = lookup({"listed_now": False, "listed_ever": False})
    assert result.data == {"listing": "not seen by NetAPI sensors"}


@pytest.mark.parametrize("answer", [{"error": {"code": "x"}}, ["x"], None])
def test_unexpected_answer_is_an_error(lookup, answer):
    result, _ = lookup(answer)
    assert (result.status, result.error) == ("error", "unexpected answer from NetAPI")


def test_failures_keep_their_status(lookup):
    response = Response()
    response.status_code = 429
    assert lookup(HTTPError(response=response))[0].status == "rate_limited"
    assert lookup(Timeout("timed out"))[0].status == "unavailable"


@pytest.mark.parametrize("ip", ["2606:4700::1111", "192.168.1.1", "127.0.0.1"])
def test_other_addresses_are_not_sent(lookup, ip):
    result, calls = lookup(LISTED, ip)
    assert result.status == "no_data" and calls == []


def test_source_is_optional_keyless_and_switchable(monkeypatch):
    from laitoxx.features.osint.advanced_web_scanner import engine

    spec = BY_ID["netapi"]
    assert not spec.mandatory and not spec.key_name
    assert provider_common._NAMESPACE_PROVIDER["netapi"] == "netapi"
    asked = []
    for name in ("internetdb", "otx", "abuseipdb", "virustotal", "urlscan", "greynoise", "netapi"):
        monkeypatch.setattr(engine.providers, name, lambda *args, name=name: asked.append(name))

    def sources(profile, enabled):
        asked.clear()
        config = {"providers": {"netapi": {"enabled": enabled}, "leakix": {"enabled": False}}}
        config["providers"]["shodan_account"] = {"enabled": False}
        scanner = engine.AdvancedWebScanner(ScanOptions(profile=profile, provider_config=config))
        for job in scanner._ip_enrichment_jobs("1.0.211.194", include_threat=False):
            job()
        return "netapi" in asked

    assert sources("maximum", True)
    assert not sources("maximum", False)
    assert not sources("minimum", True)
