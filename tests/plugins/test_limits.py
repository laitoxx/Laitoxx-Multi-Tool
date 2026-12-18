from __future__ import annotations

import threading
import time

import pytest

from laitoxx.app.plugins.limits import PluginBudgetExceeded, PluginLimits, PluginPermissions, RunBudget


def test_missing_permissions_use_defaults():
    assert PluginPermissions.from_manifest(None) == PluginPermissions()


def test_host_allowlist_is_normalized_and_covers_subdomains():
    permissions = PluginPermissions.from_manifest({"network": [" API.Example.org. ", "api.example.org"]})
    assert permissions.network is True
    assert permissions.hosts == ("api.example.org",)
    assert permissions.allows_host("api.example.org")
    assert permissions.allows_host("v2.API.example.org.")
    assert not permissions.allows_host("evilapi.example.org")
    assert not permissions.allows_host("example.org")


@pytest.mark.parametrize(
    "value",
    [
        "network",
        {"network": []},
        {"network": [""]},
        {"network": ["example.org/path"]},
        {"network": "yes"},
        {"local_network": "no"},
        {"filesystem": "all"},
        {"shell": True},
    ],
)
def test_invalid_permissions_are_rejected(value):
    with pytest.raises(ValueError):
        PluginPermissions.from_manifest(value)


def test_disabled_network_denies_every_host():
    permissions = PluginPermissions.from_manifest({"network": False})
    assert not permissions.allows_host("example.org")
    assert permissions.describe()[0] == "no internet access"


def test_describe_lists_granted_capabilities():
    rows = PluginPermissions(hosts=("a.org", "b.org"), local_network=True, filesystem="read").describe()
    assert rows == ["use only a.org, b.org", "read its own files", "reach devices on your local network"]


def test_output_is_truncated_once():
    budget = RunBudget(PluginLimits(output_bytes=10))
    assert budget.take_output("12345") == "12345"
    assert "output limit" in budget.take_output("123456")
    assert budget.take_output("a") is None


def test_output_limit_counts_utf8_bytes():
    budget = RunBudget(PluginLimits(output_bytes=4))
    assert budget.take_output("\u0436\u0436") == "\u0436\u0436"
    assert budget.take_output("x") != "x"


def test_request_budget():
    budget = RunBudget(PluginLimits(http_requests=2))
    budget.take_request()
    budget.take_request()
    with pytest.raises(PluginBudgetExceeded):
        budget.take_request()


def test_write_budget_tracks_size_total_and_file_count():
    budget = RunBudget(PluginLimits(file_write_bytes=10, total_write_bytes=15, written_files=2))
    with pytest.raises(PluginBudgetExceeded):
        budget.take_write("a", 11)
    budget.take_write("a", 8)
    budget.take_write("a", 9)
    with pytest.raises(PluginBudgetExceeded):
        budget.take_write("b", 7)
    budget.take_write("b", 6)
    with pytest.raises(PluginBudgetExceeded):
        budget.take_write("c", 1)
    assert budget.written == {"a": 9, "b": 6}


def test_cancellation_is_sticky():
    event = threading.Event()
    budget = RunBudget(cancel_event=event)
    assert budget.reason() == ""
    event.set()
    assert "cancelled" in budget.reason()
    event.clear()
    with pytest.raises(PluginBudgetExceeded, match="cancelled"):
        budget.check()


def test_instruction_limit():
    budget = RunBudget(PluginLimits(instructions=100))
    assert budget.tick(50) == ""
    assert "instruction limit" in budget.tick(60)


def test_wall_clock_limit():
    budget = RunBudget(PluginLimits(wall_seconds=1), started=time.monotonic() - 10)
    assert budget.remaining() == 0.0
    assert "time limit" in budget.reason()
    with pytest.raises(PluginBudgetExceeded):
        budget.take_request()
