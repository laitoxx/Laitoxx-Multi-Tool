from __future__ import annotations

import pytest

from laitoxx.features.network import ip_reputation


class _Reply:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def _run(monkeypatch, console, ip, reply, error=None):
    calls = []

    def fake_get(url, headers=None, params=None):
        calls.append(url)
        return reply, error

    monkeypatch.setattr(ip_reputation, "_safe_get", fake_get)
    ip_reputation._netapi_check(ip)
    return console(), calls


def test_listed_now_prints_reason_and_last_seen(monkeypatch, console):
    payload = {
        "listed_now": True,
        "listed_ever": True,
        "last_seen": "2026-12-19 15:54:54 UTC",
        "block_reason": "NetAPI network sensors: service exploit",
    }
    out, calls = _run(monkeypatch, console, "1.0.211.194", _Reply(payload))
    assert calls == ["https://netapi.com/api-json/?method=compromised-check&value=1.0.211.194"]
    assert "listed now, last seen 2026-12-19 15:54:54 UTC" in out
    assert "NetAPI network sensors: service exploit" in out


def test_listed_in_the_past_only(monkeypatch, console):
    payload = {"listed_now": False, "listed_ever": True, "last_seen": "2026-12-01", "block_reason": "scan"}
    out, _ = _run(monkeypatch, console, "203.0.113.5", _Reply(payload))
    assert "not in the live list, last seen 2026-12-01" in out


def test_not_listed(monkeypatch, console):
    out, _ = _run(monkeypatch, console, "1.1.1.1", _Reply({"listed_now": False, "listed_ever": False}))
    assert "not listed" in out


@pytest.mark.parametrize("payload", [ValueError("bad json"), {"error": "x"}, ["x"]])
def test_unexpected_answer_is_reported_not_raised(monkeypatch, console, payload):
    out, _ = _run(monkeypatch, console, "1.1.1.1", _Reply(payload))
    assert "unexpected answer" in out


def test_unreachable_service_is_reported(monkeypatch, console):
    out, _ = _run(monkeypatch, console, "1.1.1.1", None, error="request timed out")
    assert "unavailable (request timed out)" in out


def test_ipv6_is_not_sent(monkeypatch, console):
    out, calls = _run(monkeypatch, console, "2001:db8::1", _Reply({}))
    assert calls == []
    assert "IPv4 only" in out
