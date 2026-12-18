import ipaddress
from itertools import islice

from laitoxx.features.utilities.shared_utils import Color


def _row(label: str, value, width: int = 22):
    print(f"{Color.DARK_GRAY}  - {Color.LIGHT_RED}{label:<{width}}{Color.WHITE}{value}")


def _usable_range(net: ipaddress.IPv4Network) -> tuple[ipaddress.IPv4Address, ipaddress.IPv4Address]:
    # I derive the bounds arithmetically because materializing hosts() for a /8 allocates millions of objects.
    return net.network_address + 1, net.broadcast_address - 1


def cidr_calculator_tool(data=None):
    if data:
        cidr_str = data.get("cidr", "").strip()
        check_ip = data.get("check_ip", "").strip()
        subnet_count = int(data.get("subnet_count", 0))
    else:
        print(f"\n{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.DARK_RED} CIDR Calculator\n")
        cidr_str = input(
            f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.DARK_RED}"
            f" Enter CIDR (e.g. 192.168.1.0/24): {Color.RESET}"
        ).strip()
        check_ip = input(
            f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.DARK_RED}"
            f" Check if IP is in range (leave empty to skip): {Color.RESET}"
        ).strip()
        try:
            subnet_count = int(
                input(
                    f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.DARK_RED}"
                    f" Split into N subnets (0 to skip): {Color.RESET}"
                ).strip()
                or 0
            )
        except ValueError:
            subnet_count = 0

    if not cidr_str:
        print(f"{Color.DARK_GRAY}[{Color.RED}x{Color.DARK_GRAY}]{Color.RED} No CIDR provided.")
        return

    try:
        net = ipaddress.ip_network(cidr_str, strict=False)
    except ValueError as e:
        print(f"{Color.DARK_GRAY}[{Color.RED}x{Color.DARK_GRAY}]{Color.RED} Invalid CIDR notation: {e}")
        return

    is_v6 = isinstance(net, ipaddress.IPv6Network)
    version = 6 if is_v6 else 4

    print(f"\n{Color.DARK_RED}┌─[ {Color.LIGHT_RED}Network Info · IPv{version} {Color.DARK_RED}]" + "─" * 18)
    _row("CIDR", str(net))
    _row("Network address", str(net.network_address))
    _row("Prefix length", f"/{net.prefixlen}")

    if not is_v6:
        _row("Subnet mask", str(net.netmask))
        _row("Wildcard mask", str(net.hostmask))
        _row("Broadcast", str(net.broadcast_address))

    num_hosts = net.num_addresses - (2 if not is_v6 and net.prefixlen < 31 else 0)
    _row("Total addresses", f"{net.num_addresses:,}")
    _row("Usable hosts", f"{max(0, num_hosts):,}")

    if not is_v6 and net.prefixlen < 31:
        first, last = _usable_range(net)
        _row("First usable", str(first))
        _row("Last usable", str(last))
    elif is_v6:
        hosts_gen = net.hosts()
        try:
            first = next(hosts_gen)
            _row("First host", str(first))
        except StopIteration:
            pass

    if check_ip:
        print(f"\n{Color.DARK_RED}├─[ {Color.LIGHT_RED}IP Check {Color.DARK_RED}]" + "─" * 29)
        try:
            ip_obj = ipaddress.ip_address(check_ip)
            if ip_obj in net:
                print(
                    f"{Color.DARK_GRAY}  [{Color.LIGHT_GREEN}OK{Color.DARK_GRAY}]"
                    f"{Color.LIGHT_GREEN} {check_ip} is IN {net}"
                )
            else:
                print(f"{Color.DARK_GRAY}  [{Color.RED}x{Color.DARK_GRAY}]{Color.RED} {check_ip} is NOT in {net}")
        except ValueError as e:
            print(f"{Color.DARK_GRAY}  [{Color.RED}x{Color.DARK_GRAY}]{Color.RED} Invalid IP: {e}")

    if subnet_count and subnet_count > 1:
        print(f"\n{Color.DARK_RED}├─[ {Color.LIGHT_RED}Subnets ({subnet_count}) {Color.DARK_RED}]" + "─" * 24)

        bits_needed = (subnet_count - 1).bit_length()
        new_prefix = net.prefixlen + bits_needed

        max_prefix = 128 if is_v6 else 32
        if new_prefix > max_prefix:
            print(
                f"{Color.DARK_GRAY}  [{Color.RED}x{Color.DARK_GRAY}]{Color.RED}"
                f" Cannot split /{net.prefixlen} into {subnet_count} subnets"
                f" (would require /{new_prefix})."
            )
        else:
            total_subnets = 1 << bits_needed
            display_limit = min(total_subnets, 16)
            per_subnet = 1 << (max_prefix - new_prefix)

            print(
                f"{Color.DARK_GRAY}  New prefix: {Color.WHITE}/{new_prefix}"
                f"  {Color.DARK_GRAY}Addresses/subnet: {Color.WHITE}{per_subnet:,}"
                f"  {Color.DARK_GRAY}Total subnets: {Color.WHITE}{total_subnets}"
            )
            print(f"{Color.DARK_RED}  {'─' * 40}")

            for i, sn in enumerate(islice(net.subnets(new_prefix=new_prefix), display_limit)):
                if not is_v6 and sn.prefixlen < 31:
                    first, last = _usable_range(sn)
                    detail = f"  {Color.DARK_GRAY}hosts: {Color.WHITE}{first} - {last}"
                else:
                    detail = ""
                print(
                    f"{Color.DARK_GRAY}  [{Color.LIGHT_RED}{i + 1:>3}{Color.DARK_GRAY}]"
                    f"  {Color.WHITE}{str(sn):<22}{detail}"
                )

            if total_subnets > display_limit:
                print(f"{Color.DARK_GRAY}  ... ({total_subnets - display_limit} more subnets)")

    print(f"\n{Color.DARK_RED}└" + "─" * 45)
    print(f"{Color.DARK_GRAY}[{Color.LIGHT_GREEN}OK{Color.DARK_GRAY}]{Color.LIGHT_GREEN} CIDR calculation complete.")
