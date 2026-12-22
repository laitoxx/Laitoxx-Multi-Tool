from __future__ import annotations

import pytest

from laitoxx.features.network import ip_exposure, ip_reputation, ip_runtime


class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


@pytest.fixture
def providers(monkeypatch):
    for variable in ip_runtime._KEY_VARIABLES.values():
        monkeypatch.delenv(variable, raising=False)
    values: dict = {}
    monkeypatch.setitem(ip_runtime.settings._data, "advanced_web_scanner", {"providers": values})
    return values


def test_key_comes_from_scanner_settings_and_environment_wins(providers, monkeypatch):
    assert ip_runtime._api_key("shodan") == ""
    providers["shodan"] = {"key": " saved "}
    assert ip_runtime._api_key("shodan") == "saved"
    monkeypatch.setenv("SHODAN_API_KEY", "from-env")
    assert ip_runtime._api_key("shodan") == "from-env"


@pytest.mark.parametrize("options", [{"enabled": False}, {"auth_mode": "anonymous"}])
def test_disabled_or_anonymous_provider_gets_no_key(providers, options):
    providers["virustotal"] = {"key": "saved", **options}
    assert ip_runtime._api_key("virustotal") == ""


def test_reputation_queries_only_configured_providers(providers, monkeypatch, console):
    calls = []

    def fake_get(url, headers=None, params=None):
        calls.append((url, headers))
        if "abuseipdb" in url:
            return FakeResponse({"data": {"abuseConfidenceScore": 77, "totalReports": 3}}), None
        return None, "HTTP 404"

    monkeypatch.setattr(ip_reputation, "_safe_get", fake_get)
    ip_reputation._layer_reputation("192.0.2.1")
    assert len(calls) == 1
    calls.clear()
    providers["abuseipdb"] = {"key": "abuse-key"}
    providers["virustotal"] = {"key": "vt-key"}
    ip_reputation._layer_reputation("192.0.2.1")
    assert [headers for _url, headers in calls[1:]] == [
        {"Key": "abuse-key", "Accept": "application/json"},
        {"x-apikey": "vt-key"},
    ]
    output = console()
    assert "77/100" in output and "VirusTotal failed: HTTP 404" in output


def test_shodan_error_does_not_print_the_key(providers, monkeypatch, console):
    providers["shodan"] = {"key": "secret-key"}
    monkeypatch.setattr(ip_exposure, "_safe_get", lambda *_a, **_k: (None, "failed: /host?key=secret-key"))
    ip_exposure._layer_ports("192.0.2.1", (FakeResponse({"ports": [80]}), None))
    output = console()
    assert "Shodan failed" in output and "secret-key" not in output
