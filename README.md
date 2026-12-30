# Laitoxx Multi-Tool 3.1.0

[English](README.md) | [Русский](docs/README.ru.md) | [Українська](docs/README.uk.md) | [Türkçe](docs/README.tr.md)

<img src="./docs/images/workspace-refresh.png" alt="Laitoxx Multi-Tool interface" width="100%"/>

> **Windows portable build:** download `Laitoxx-Portable-Windows-x64.zip` from the
> [3.1.0 release](https://github.com/laitoxx/Laitoxx-Multi-Tool/releases/tag/v3.1.0),
> extract the whole archive to a writable folder and run `Laitoxx.exe`. No Python
> installation is needed. Back up important reports and settings before upgrading from 2.x.

Laitoxx is a desktop OSINT and defensive-security workspace for collecting,
correlating, and exporting public technical evidence. It combines focused
investigation tools, local analysis, relationship graphs, and an extensible Lua
plugin system in a PyQt6 interface.

Use Laitoxx only on systems and data that you own or are explicitly authorized
to investigate. The project is intended for education, research, incident
response, and legitimate security assessment. The developers are not
responsible for misuse.

## What is new in 3.1

- **Security fixes:** TLS certificates are verified on every connection, and Lua
  plugins can no longer be directed to local network addresses through DNS.
- **Site Passport:** one check replaces four website tools, grades the site from
  A to F and shows what changed since the previous check.
- **Corrected results:** database search, Check IP and steganography fixes.

## What is new in 3.0

- **Minecraft Nickname Search:** resolves a Java Edition nickname or UUID into
  name history, servers played, server profiles, skins and capes, sanctions,
  Discord links, server infrastructure and correlated accounts.
- **Designed HTML and PDF reports:** every tool exports a report whose cover,
  palette and layout are built for that report type.
- **Stricter Lua sandbox:** time, instruction, output, HTTP and file budgets,
  cancellation, SSRF protection on every redirect and manifest permissions.

- **GUI stability and responsiveness:** repaired Google OSINT opening and image
  result formatting, safe tool closure during background work, and TONgue tables
  that render values on demand. Graph and JSON preparation runs in the background
  when their tabs are opened; the complete report remains available for export.
- **Theme compatibility:** all 14 bundled palettes use schema 2, including Dracula.
  Legacy user themes migrate on load and retain explicit color overrides.

- **Modular Lua plugins:** manifest-based projects, local `require`, a compact
  HTTP/JSON SDK and a multi-file editor. Single-file plugins remain compatible.
- **Flexible proxy routing:** shared HTTP/DNS/TCP policy, separate Lua plugin
  rules, domain suffixes and IPv4/IPv6 networks. The default direct exceptions
  for `.ru`, `.su`, `.cn` and RU/CN allocations can be disabled.
- **Startup identity:** an inverted pentagram with LTX, a translucent splash
  background and readable progress logs. A missing background is handled safely.
- **Complete UI catalogs:** English, Russian, Ukrainian and Turkish share 1107
  top-level keys, with nested theme fields and format placeholders checked in CI.

- **Advanced Web Scanner:** correlates DNS, registration, certificates,
  routing, exposed services, threat intelligence, archives, and vulnerability
  sources in one evidence graph and timeline. Passive collection is the
  default; bounded local validation is opt-in.
- **TONgue:** pivots from Telegram identities, TON addresses, collectible
  Gifts, NFTs, and public transaction evidence into a unified investigation
  graph with JSON/CSV reporting.
- **Masscan workspace:** replaces the legacy Nmap-based port scanner with
  Masscan 1.3.2 discovery, bounded banner collection, and local service
  fingerprinting.
- **CogniPass integration:** builds the pinned Zig password-generation engine
  for the current CPU and exposes it through a dedicated GUI.
- **Investigation-focused tools:** new IOC extraction, Domain Intelligence,
  structured Web Crawler, steganography workspace, and an 86-mode Text Cipher.
- **Reworked foundations:** feature-oriented `src` architecture, lazy tool
  loading, centralized network policy, OS-specific runtime storage, safer Lua
  plugins, modular GUI controllers, and reusable graph/report primitives.

See [CHANGELOG.md](CHANGELOG.md) for the complete change list and the
comparison baseline.

## Capabilities

### OSINT and investigations

- IP intelligence with geolocation, reputation, exposure, and HTTP evidence.
- Domain Intelligence with DNS, RDAP, HTTP, TLS, certificate, and bounded
  subdomain discovery.
- Username OSINT across 500+ catalogued sites, provider health tracking,
  nickname generation, profile evidence, avatar handling, and graph export.
- Email validation and public enrichment.
- Google dork builder, local database search, image search, and forensic image
  inspection.
- Global Wi-Fi/MAC lookup through public positioning data.
- Structured website crawling with scope controls, endpoint/form discovery,
  reports, and graph projection.
- IOC extraction for IPs, domains, URLs, email addresses, phone numbers,
  hashes, JWTs, and usernames.
- TONgue investigations for Telegram, TON wallets, Gifts, NFTs, ownership
  history, movements, and public evidence.
- Minecraft Nickname Search for Java Edition accounts: identity, name and skin
  history, server sightings, profiles, capes, sanctions, Discord and alt leads.

### Web and network assessment

- Advanced Web Scanner with evidence provenance, confidence states, quotas,
  caching, timelines, and relationship graphs.
- Optional local validation with Naabu, httpx, Nuclei, and an existing WPScan
  installation.
- Masscan port discovery with local banner and service fingerprint analysis.
- Site Passport: response, certificate, technologies, CMS, exposed files, CORS,
  redirects, and security headers in one check, with a grade and a comparison
  with the previous check.
- Email Analyzer: path of a letter, SPF, DKIM and DMARC results, forged senders,
  misleading links, and dangerous attachments from an `.eml` file or headers.
- Telegram Worker: ID, data center, usernames, registration month and photo dates
  of users, bots, channels and groups, search in public chats and active authors,
  read through your own account.
- JWT analysis.
- IPv4/IPv6 CIDR calculator and regular-expression tester.

### Local utilities

- Metadata inspection, privacy scoring, sanitization, and file forensics.
- Steganography encoding, extraction, inspection, capacity checks, and
  authenticated/encrypted payload support.
- Text hashing, hash identification, and rainbow-table generation.
- Text Cipher with automatic detection of encoding chains, 86 local encodings, classical ciphers, text operations,
  hashes, number/date/color conversions, and symbol transformations.
- Standard password generator and the separate CogniPass targeted generator.
- Native relationship graph editor with layouts, styling, imports, exports,
  analysis, and undoable editing.

### Command line and AI assistants

`cli.py` runs the tools without a window. Text goes to the standard output,
`--json` prints the complete result, and `--report FILE.html` saves a report:

```
venv/Scripts/python cli.py --help
venv/Scripts/python cli.py domain example.com --report example.html
venv/Scripts/python cli.py extract @server.log --json
venv/Scripts/python cli.py graph-convert case.json case.graphml
```

On Linux and macOS, use `venv/bin/python`. The portable build has no command line.

`cli.py mcp` is a server for AI assistants that support the Model Context
Protocol. Add it to the settings of the assistant with absolute paths:

```json
{"mcpServers": {"laitoxx": {"command": "C:/Laitoxx/venv/Scripts/python.exe", "args": ["C:/Laitoxx/cli.py", "mcp"]}}}
```

The assistant gets the same searches, but no access to files. Values you ask
about and the results pass through the assistant.

### Telegram Worker

1. Open Telegram Worker and set a password. Sessions are stored only in
   `telegram/vault.json` of the data folder, encrypted with AES-256-GCM and a key
   derived with scrypt. A forgotten password cannot be restored.
2. Add your account: log in with a phone number, or import a `.session` file of
   Telethon, Pyrogram (schemas 3 and 4) or grammers. The import uses
   [grammpars](https://crates.io/crates/grammpars), which the installer builds
   with Rust. To add it later:

   ```
   venv/Scripts/python scripts/install_grammpars.py --dest venv/Scripts
   ```

3. An API ID and API hash come from <https://my.telegram.org>. All fields of the
   device are required, because Telegram may block accounts without them.

The tool only reads: it does not join, write or mark anything as read. It opens
one value at a time, with a pause, and does not collect member lists. Messages
are available only from public channels and groups. Telegram may still limit an
account for automatic requests, so a separate one is safer.

The Connections mode shows who is linked to a profile. It reads public gifts,
pinned stories, mentions in the description, the personal channel and TON wallets
of collectible gifts, then does the same for people around the profile. Every
person gets a strength and the reasons for it: mutual gifts, a gift near the
birthday, common contacts and others. Several profiles can be compared to find a
path between them. The result opens as a graph with profile photos instead of
icons and exports as a report. Hidden
senders stay hidden, and profiles with 1000 gifts or more do not connect people.
Links are a reason to check further, not proof that people know each other.

With "Follow links" on, the search also reads descriptions, personal channels
and their latest 100 posts. It takes only links to public channels and groups,
opens up to 40 of them as ordinary pages of t.me and looks for the same places
and for links to each other. Private invitations are skipped, and channels with
50,000 subscribers or more do not connect people. A common place means that both
sides link to it: Telegram does not show in which groups another person is.
Channels, groups and bots are listed separately with the people around them and
are not counted as people.

The Profile photos mode loads the photos available to your account, up to 300,
and shows when each one was added to the profile, with seconds, in UTC. It also
finds similar photos, active hours and days, and the longest break. Photos can be
saved or opened in the image search. They are kept only in memory until you save
or open them. Telegram removes the original metadata, so the place and the time
of shooting are unknown.

The Wallets button works with TONgue. It opens a wallet of a gift in TONgue, or
checks TON transfers between the people found. The check sends the wallet
addresses to toncenter.com, so it runs only on request. While Telegram Worker is
open and unlocked, TONgue also takes gift data from it: the owner, the first
sender and owner, and the wallet, if Telegram shows them.

AI assistants get `telegram_profile`, `telegram_photos`, `telegram_messages`,
`telegram_connections`, `telegram_gift` and `telegram_accounts` through `cli.py mcp`. The assistant never sees the password:
the first request opens a window for it. Without a screen, set the
`LAITOXX_TELEGRAM_PASSWORD` variable for the server.

### Rules for conclusions

The Conclusions button of the graph editor and `cli.py graph-check case.json`
look for meaningful combinations in a graph. The built-in rules are in
`resources/graph_rules.json`. To add your own, put a JSON file into the
`graph_rules` data folder; the button "Rules folder" opens it:

```json
[{
  "id": "shared_mail_server", "severity": "medium", "kind": "linked", "minimum": 3,
  "title": "One mail server serves several websites", "advice": "Compare their owners",
  "nodes": {"types": ["Website"]}, "neighbors": {"types": ["Website"]}, "relation": "mail server"
}]
```

- `kind`: `node` finds elements by themselves, `linked` finds elements with at
  least `minimum` matching neighbors, `same` finds elements with equal values of
  the metadata fields listed in `same`. `distinct` names a field whose values
  must differ.
- `nodes` and `neighbors`: `types`, `label` (a regular expression), `fields`
  (field names with regular expressions), `younger_than_days` and
  `expires_within_days` (date fields with numbers of days).
- `severity`: `high`, `medium`, `low` or `info`.

A conclusion is a hint to verify, not a proof.

### Application platform

- Compact loading window with progress and logs, theme-aware SVG icons, and
  short interaction animations that respect performance mode.

- PyQt6 desktop interface with themes, background customization, command
  palette, task controls, and four UI languages.
- Lua plugin discovery, configuration, syntax tooling, restricted execution
  environment, and host APIs for graph and OSINT services.
- Shared HTTP, HTTPS CONNECT and SOCKS5 routing, including redirect decisions,
  domain/CIDR exceptions and separate plugin rules. Unmanaged external Python
  DNS/socket connections are blocked while proxy routing is active.
- Structured reports, reusable evidence graphs, local caching, rate-limit
  tracking, cooperative cancellation, and partial-result handling.
- HTML and PDF report export for every tool and plugin run, with a distinct
  document design per report type.

## Requirements

- Windows, Linux, or macOS on a supported x86/x64 or ARM64 platform.
- Python **3.11 through 3.14** (standard CPython builds with the GIL).
- Internet access for dependency installation and online OSINT providers.
- Git is recommended. It is also used as a verified fallback when a pinned
  source archive cannot be downloaded normally.
- Masscan source build:
  - Linux/FreeBSD: `make` and a C compiler such as GCC or Clang;
  - macOS: `make` and Xcode Command Line Tools;
  - Windows: MinGW with `mingw32-make` and GCC or Clang, plus an
    Npcap-compatible packet driver for scanning.
- Administrator/root or the appropriate raw-packet capability is normally
  required to run Masscan. Installation itself does not grant these rights.

## Installation

### Clone with Git

```sh
git clone https://github.com/laitoxx/Laitoxx-Multi-Tool.git
cd Laitoxx-Multi-Tool
```

Alternatively, select **Code → Download ZIP** on GitHub, extract the archive,
and open a terminal in the extracted directory.

### Linux and macOS

```sh
chmod +x install.sh
./install.sh
python3 start.py
```

### Windows

Run `install.bat` from Command Prompt or double-click it, then start the app:

```cmd
install.bat
python start.py
```

On Windows, double-click `start.pyw` to launch without a console. Startup
progress and logs appear in a small loading window. Network checks continue
in the background once the workspace is ready. See [visual update](docs/VISUAL_UPDATE.md).

The installer creates `venv`, installs the Python requirements, builds
CogniPass, installs verified standalone scanner releases, and builds the pinned
Masscan source for the current OS and CPU. A missing compiler, unsupported
platform, download/checksum failure, blocked file, or failed dependency is
reported explicitly; the installer does not print a successful completion when
a required component group failed.

The following scanner versions are pinned for this release:

| Component | Installed version/source | Installation method |
| --- | --- | --- |
| CogniPass | pinned commit `1062c39102a8868e2a48a7496047eb24497d67bd` | local optimized Zig build |
| Masscan | 1.3.2 | verified official source build |
| Nuclei | 3.11.0 | verified standalone release |
| httpx | 1.10.0 | verified standalone release |
| Naabu | 2.6.1 | verified standalone release |

WPScan is optional and is not downloaded automatically because its official
CLI requires Ruby and native build dependencies. If `wpscan` already exists in
`PATH`, Laitoxx detects it; otherwise the remaining passive and active stages
continue to work.

## Running and updating

Always start the project through `start.py`. It verifies that the local virtual
environment exists, runs a connectivity check, and then launches the GUI with
the correct `src` import path.

```sh
python3 start.py   # Linux/macOS
python start.py    # Windows
```

Git-based installations can check their configured upstream before launch.
ZIP/source snapshots without `.git` metadata skip the update check cleanly.

Writable data is stored outside the source tree:

- Linux: `${XDG_DATA_HOME:-~/.local/share}/laitoxx`
- macOS: `~/Library/Application Support/Laitoxx`
- Windows: `%LOCALAPPDATA%\Laitoxx`

Set `LAITOXX_DATA_DIR` to use a different data directory.

## Advanced Web Scanner setup

The first Advanced Web Scanner run opens a provider setup audit. The baseline
uses public endpoints plus free IPinfo Lite and AbuseIPDB credentials. Optional
providers can be enabled individually. Supported environment overrides include:

```text
IPINFO_TOKEN, OTX_API_KEY, ABUSEIPDB_API_KEY, NVD_API_KEY,
SHODAN_API_KEY, VIRUSTOTAL_API_KEY, URLSCAN_API_KEY,
GREYNOISE_API_KEY, GITHUB_TOKEN, VULNCHECK_API_TOKEN,
WPSCAN_API_TOKEN, HACKERTARGET_API_KEY, WHOISJSON_API_KEY,
BOTOI_API_KEY, LEAKIX_API_KEY, CERTSPOTTER_API_TOKEN
```

Local tool paths can be overridden with `LAITOXX_<TOOL>_PATH`. Provider quotas,
cooldowns, cache state, partial failures, and evidence timestamps remain visible
in reports. Technical details are documented in
[`src/laitoxx/features/osint/advanced_web_scanner/README.md`](src/laitoxx/features/osint/advanced_web_scanner/README.md).

## Plugins

Create a project in the plugin builder or place a directory containing
`plugin.json`, `main.lua` and local modules in `lua_plugins/`. Use
`require("lib.provider")` to split providers, parsing and presentation. The editor
opens manifests, switches files, adds modules and checks all Lua sources with the
Lua compiler. Existing single-file plugins and host APIs remain supported.

- [Modular plugin guide and SDK](PLUGINS.md)
- [Working modular IP Lookup](lua_plugins/ip_lookup/plugin.json)
- [Legacy single-file template](lua_plugins/_template.lua)

## Proxy settings

Settings > Proxy provides separate Application and Plugins tabs. Each accepts
always-proxy and always-direct domain suffixes and IPv4/IPv6 CIDRs. Plugin rules
precede application rules; proxy rules win within a scope. Plugins can inherit
application routing or use their own default route.

By default, `.ru`, `.su`, `.cn` and the bundled RU/CN IP allocations bypass the
proxy. One checkbox disables these defaults. The offline IP lists describe RIR
registration countries, not guaranteed physical locations. A failed proxy never
silently falls back to a direct destination connection.

See [network routing](NETWORKING.md) for precedence, DNS behavior, source data,
external-tool restrictions and the system-browser boundary.

The startup window uses `src/laitoxx/interfaces/gui/bg.png` as a translucent
background. Missing, corrupt or oversized images fall back to the dark background
without interrupting startup. Logs remain on a dark panel. The SVG brand and
Windows icon use the inverted pentagram with two upper points and LTX lettering.

## Architecture and validation

The application now uses a feature-oriented package layout:

- `laitoxx.app` - composition root, tool catalog, and plugin runtime;
- `laitoxx.core` - settings, localization, paths, TLS, and network policy;
- `laitoxx.features` - independent OSINT, network, web-audit, crypto, and
  utility features;
- `laitoxx.interfaces.gui` - PyQt presentation and controllers;
- `laitoxx.shared` - graph, execution, and report primitives.

Tool handlers are declared as import paths and loaded only when selected, so an
optional feature failure does not prevent the main interface from starting.
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for dependency rules and
extension guidance.

Maintainer checks include:

```sh
venv/bin/python scripts/verify_dependencies.py
venv/bin/python scripts/check_structure.py
venv/bin/python scripts/verify_architecture.py
```

New documentation inside `/docs/` is ignored by Git. Previously tracked files
remain tracked; the plugin and network guides live at the repository root.

Runtime audit scripts for routing, plugins, translations, the core, GUI, workers, providers, text transforms,
steganography, Web OSINT, and TONgue are available under `scripts/`.

## Notes

- Report problems with the operating system, Laitoxx version, full error text
  and reproduction steps.
- Active network validation is disabled until explicitly confirmed for the
  current scan. Never scan third-party infrastructure without authorization.
- Online provider coverage depends on credentials, quotas, availability, and
  the target type. Partial results are expected and retained with their source
  state.
- Local scanners are intentionally disabled while application proxy routing is
  enabled because raw/local tools cannot guarantee use of that route.

## Notices

Redistributable fingerprint data and third-party components retain their own
licenses. Provenance, versions, and license texts are listed in
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

[Public contact lookups: sources, status semantics and limits](docs/CONTACT_LOOKUP.md).
