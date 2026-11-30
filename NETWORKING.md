# Network routing

Settings > Proxy configures HTTP, HTTPS CONNECT or SOCKS5, credentials and separate
Application and Plugins rules. Enabling SOCKS5 also enables remote DNS at the
proxy. Changes are evaluated for subsequent requests, including requests from
previously created sessions and each redirect. Requests, asynchronous HTTP,
HTTPX, TCP/TLS probes, Lua HTTP APIs and embedded IP-map resources share the policy.

Enter one domain suffix or IPv4/IPv6 CIDR per line. Commas are also accepted.
`example.org`, `.example.org` and `*.example.org` match the domain and its
subdomains, but never `example.org.attacker.net`. URLs and paths are not rules.
CIDRs are normalized to their network boundary.

## Order of decisions

When the proxy is disabled, traffic is direct. When enabled:

1. For a Lua plugin, evaluate its explicit proxy rules, then its direct rules.
   A plugin default of Proxy or Direct ends evaluation; Inherit continues to the
   application rules. Explicit plugin rules still precede its selected default.
2. Evaluate application proxy rules, then application direct rules.
3. Allow loopback, then apply the optional built-in direct exceptions.
4. Send all remaining traffic through the configured proxy.

Within a scope, a matching proxy domain or CIDR wins over a direct rule. Plugin
rules take precedence over application rules, even when one is a domain and the
other a CIDR. Domain-only decisions avoid DNS when no higher-priority IP rule
needs evaluation. If an IP-based decision is necessary, DNS-over-HTTPS through
the proxy resolves the hostname. Protected answers are cached briefly and reused
for the direct connection. A direct CIDR or country decision requires all
returned addresses to qualify; any matching proxy CIDR selects the proxy.

For example, putting `.ru` in Application > Always proxy overrides its built-in
direct exception. Putting `example.org` in Plugins > Always bypass affects Lua
plugin requests while application tools continue to follow Application rules.
Choose Plugins > Proxy by default to send unmatched plugin requests through the
proxy regardless of the application defaults.

## Default direct exceptions

The checkbox for `.ru`, `.su`, `.cn` and RU/CN allocations is enabled by default.
Disable it to remove both the domain and country-allocation exceptions. Custom
rules remain in effect. Loopback remains direct unless an explicit rule selects
the proxy.

The offline RU/CN IPv4 and IPv6 lists are a 2026-10-09 snapshot of
[ipverse/rir-ip](https://github.com/ipverse/rir-ip). They describe RIR registration
countries, which do not guarantee the physical location of a server. There is no
startup download or external geolocation request for this list. Source URLs,
SHA-256 hashes and retrieval date are recorded in
[resources/network/sources.json](resources/network/sources.json); the data uses
[CC0](licenses/network/ipverse-CC0.txt). Maintainers can refresh the snapshot with
`PYTHONPATH=src python scripts/refresh_network_ranges.py`, then review the data and
metadata changes together.

## Failure behavior and scope

A failed proxy connection or protected DNS lookup never causes an automatic
retry directly to the destination. Explicit direct rules and enabled defaults
are intentional exceptions. Python DNS/socket guards reject unmanaged external
connections while proxy routing is active. Plugin HTTP calls cannot override
this using request-level proxy arguments. Cross-origin redirects strip
credentials and re-evaluate routing.

Native active scanners, automatic Git network updates and legacy shell/Python
plugin processes are disabled while the proxy is enabled because their traffic
cannot be governed reliably by this manager. Managed source/archive downloads
remain available. Git download fallbacks and automatic installation of a missing
Zig toolchain are also disabled in that mode. Install external toolchains before
enabling the application proxy. CLI binary installers load the saved proxy rules.

The embedded IP map fetches resources through bounded background workers and the
manager. Chromium's independent HTTP stack is directed to a local sink, so it
cannot fall back to a direct external connection. Resource errors leave the map
incomplete without bypassing proxy rules.

This is application routing, not a system VPN. Links explicitly opened in the
system browser follow that browser's own settings. Initial operating-system and
Python dependency installation runs outside the application. Resolving a proxy
endpoint specified as a hostname uses the system resolver; use its IP address to
avoid that lookup. An already running external process or request is not migrated
when settings change.
