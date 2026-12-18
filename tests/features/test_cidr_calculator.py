from __future__ import annotations

import ipaddress
import re
import time

import pytest

from laitoxx.features.network import cidr_calculator
from laitoxx.features.network.cidr_calculator import cidr_calculator_tool


def _value(output: str, label: str) -> str:
    match = re.search(rf"^\s*- {re.escape(label)}\s+(.+)$", output, re.M)
    assert match, (label, output)
    return match.group(1).strip()


def test_ipv4_network_summary(console):
    cidr_calculator_tool({"cidr": "192.168.1.77/24"})
    output = console()
    assert _value(output, "CIDR") == "192.168.1.0/24"
    assert _value(output, "Subnet mask") == "255.255.255.0"
    assert _value(output, "Wildcard mask") == "0.0.0.255"
    assert _value(output, "Broadcast") == "192.168.1.255"
    assert _value(output, "Usable hosts") == "254"
    assert _value(output, "First usable") == "192.168.1.1"
    assert _value(output, "Last usable") == "192.168.1.254"


@pytest.mark.parametrize("prefix", ["/31", "/32"])
def test_point_to_point_networks_have_no_reserved_addresses(console, prefix):
    cidr_calculator_tool({"cidr": "10.0.0.0" + prefix})
    output = console()
    assert _value(output, "Usable hosts") == _value(output, "Total addresses")
    assert "First usable" not in output


def test_large_network_is_summarized_quickly(console):
    started = time.perf_counter()
    cidr_calculator_tool({"cidr": "10.0.0.0/8", "subnet_count": 4096})
    elapsed = time.perf_counter() - started
    output = console()
    assert _value(output, "Usable hosts") == "16,777,214"
    assert _value(output, "Last usable") == "10.255.255.254"
    assert "Total subnets: 4096" in output
    assert "(4080 more subnets)" in output
    assert elapsed < 2


def test_subnet_split_rounds_up_to_power_of_two(console):
    cidr_calculator_tool({"cidr": "192.168.0.0/24", "subnet_count": 3})
    output = console()
    assert "New prefix: /26" in output
    assert "Addresses/subnet: 64" in output
    assert "192.168.0.192/26" in output
    assert "hosts: 192.168.0.129 - 192.168.0.190" in output


def test_impossible_split_is_reported(console):
    cidr_calculator_tool({"cidr": "10.0.0.0/30", "subnet_count": 8})
    assert "would require /33" in console()


def test_ip_membership(console):
    cidr_calculator_tool({"cidr": "10.0.0.0/8", "check_ip": "10.20.30.40"})
    assert "10.20.30.40 is IN 10.0.0.0/8" in console()
    cidr_calculator_tool({"cidr": "10.0.0.0/8", "check_ip": "11.0.0.1"})
    assert "11.0.0.1 is NOT in 10.0.0.0/8" in console()
    cidr_calculator_tool({"cidr": "10.0.0.0/8", "check_ip": "nope"})
    assert "Invalid IP" in console()


def test_ipv6_summary(console):
    cidr_calculator_tool({"cidr": "2001:db8::/126"})
    output = console()
    assert "IPv6" in output
    assert _value(output, "Total addresses") == "4"
    assert _value(output, "First host") == "2001:db8::1"
    assert "Broadcast" not in output


@pytest.mark.parametrize(("data", "message"), [({"cidr": ""}, "No CIDR provided"), ({"cidr": "300.1.1.0/24"}, "Invalid CIDR")])
def test_invalid_input(console, data, message):
    cidr_calculator_tool(data)
    assert message in console()


def test_usable_range_matches_hosts():
    network = ipaddress.ip_network("172.16.4.0/22")
    hosts = list(network.hosts())
    assert cidr_calculator._usable_range(network) == (hosts[0], hosts[-1])
