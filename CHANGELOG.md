# Changelog

This file records user-visible changes to Laitoxx Multi-Tool. The
`3.0.0-rc.1` and `3.0.0` notes compare the release with the public GitHub
`main` baseline at commit `b9fa44993dd67da8194cf532016cbf68409c4819`
(2026-07-14), whose README identifies the published line as 2.3.2.

## [Unreleased]

### Added

- Telegram Worker: the Wait for a call mode shows which Telegram client an
  incoming call comes from and the range of its app versions. The program only
  listens: it does not answer, call anyone or look for IP addresses.
- Telegram Worker: the Profile photos mode shows when each photo of a user,
  channel or group was added, with seconds, and finds similar photos, active
  hours and breaks. Photos can be saved or opened in the image search. AI
  assistants get the same data without the pictures through `telegram_photos`.
- Telegram Worker: Connections follows links to public channels and groups from
  descriptions and personal channels. It finds common places and profiles that
  link to each other.
- Graph editor shows profile photos instead of icons in graphs from Telegram
  Worker. The photos are saved with the graph.
- IOC Extractor: Nano (XNO) wallet addresses (`nano_` and legacy `xrb_`),
  kept only when their BLAKE2b checksum is valid, shown in their own section
  and added to the graph like Bitcoin and Ethereum wallets.
- Email OSINT: an optional check of twenty-two services shows where an address is
  registered. GitHub also gives a link to the account. The check is off by
  default, sends no messages to the owner of the address and skips services
  that ask for a captcha.
- Phone OSINT: an optional check shows whether a number is registered on
  Rabota.md and its public WhatsApp name, which is mostly available for
  business accounts.
- Email Analyzer: opens an `.eml` file or pasted headers and shows the path of
  the letter, SPF, DKIM and DMARC results, a forged sender, misleading links and
  dangerous attachments. The analysis is local. Optional DNS requests verify the
  DKIM signature with the key of the sender. Found traces can be sent to the
  relationship graph or to IOC Extractor. It also recognizes names and domains
  that imitate well-known brands, for example `paypa1`.
- Search Nick reads more than twenty public APIs, among them Lichess, Codeforces, Docker
  Hub, Bluesky, Mastodon, Habr and Wikipedia. The Profile data button shows names,
  registration dates, places, counters and links published in found profiles.
  Reports, exports and the graph include them; linked accounts are not searched
  automatically.
- Text Cipher finds the encoding by itself: the new button tries chains such as
  Hex, Base64 and gzip, simple ciphers, the wrong keyboard layout and the wrong
  character set, and ranks the readable results.
- Graph editor: the context menu of a node finds related data and adds it to the
  graph, for example subdomains, DNS records, the owner of an IP address, public
  accounts of a username or registrations of an email. Every step is started by
  the user; found nodes are not searched automatically.
- Graph editor opens and saves GraphML and GEXF files, so graphs can be exchanged
  with Gephi, yEd, Cytoscape and SpiderFoot.
- Command line: `cli.py` runs searches and local tools without a window and
  prints text or JSON. `cli.py mcp` lets AI assistants use the same tools through
  the Model Context Protocol.
- Graph editor: the Conclusions button checks the graph with thirteen rules, for
  example open remote access ports, recently registered domains or accounts that
  publish the same link. Each conclusion shows its elements on the board and says
  how to verify it. Own rules are JSON files in the `graph_rules` data folder;
  `cli.py graph-check` does the same without a window.
- Advanced Web Scanner: optional NetAPI source in the maximum profile. It shows
  whether a public IPv4 address attacked NetAPI's sensors in the last 48 hours,
  needs no key and can be turned off in the scanner settings.
- Telegram Worker reads users, bots, channels, groups and invite links through
  your own Telegram account: ID, data center, usernames, registration month, photo
  dates and linked channels. It also searches public chats and shows their active
  authors. Accounts are added by a login or from `.session` files of Telethon,
  Pyrogram and grammers, and are stored encrypted with a required password. AI
  assistants can use it through `cli.py mcp` without seeing the password.
- Telegram Worker finds connections of a profile by public gifts, pinned stories,
  mentions and gift wallets, up to three steps deep. It explains the strength of
  each link, finds circles of people and paths between profiles, and opens the
  result as a graph or a report.
- Telegram Worker and TONgue work together: wallets of gifts open in TONgue, TON
  transfers between connected people are checked on request, and TONgue takes
  owners and contracts of gifts from Telegram. TONgue also accepts TON domains.

### Changed

- All 14 color themes are redrawn. Each has its own character, readable text on
  every surface and clearer accents. Themes saved by the user keep their colors.

### Fixed

- Light themes work in more windows. Settings, graph dialogs, IP and MAC
  results, checkboxes, list arrows and main buttons no longer keep dark colors or
  unreadable text.
- Presets in the theme editor match the bundled themes with the same names.
- `cli.py` and its server for AI assistants follow the proxy settings. In earlier
  development builds, their requests went directly even with the proxy enabled.
- Site Passport no longer lists the same product twice when the server header
  repeats its name, for example Cloudflare.
- Site Passport shows which robots a `robots.txt` ban applies to. Previously, a
  ban for one robot looked like the whole site was closed to search engines.
- Email and phone reports count sources without data as "Not found". Previously,
  they were counted as unavailable.
- The application no longer crashes in the background when it is closed after
  tool windows were opened.

## [3.1.0] - 2026-12-23

This release fixes two security problems. Updating is recommended for everyone
who uses 3.0.0.

### Security

- TLS certificates are verified on every connection. Previously, parallel
  requests, including those of Lua plugins and requests through a proxy, could
  accept an untrusted certificate.
- Lua plugins connect only to the network addresses that passed the safety
  check. Previously, a specially configured DNS server could direct a plugin
  request to the user's computer or local network. When a
  proxy is used, the proxy still chooses the final address.

### Added

- Site Passport: one address and one run instead of four separate tools. It
  shows the response, certificate, technologies, CMS version, public and
  exposed files, CORS, open redirects, cookies and security headers, gives a
  grade from A to F with advice for every problem, and compares the result with
  the previous check of the same address.

### Fixed

- Database search shows every matching line of a text file (up to 100) instead
  of the first one, ignores letter case in every format including Cyrillic in
  SQLite, and searches the first line of files without a header. Its report no
  longer claims that nothing was found.
- Check IP uses the AbuseIPDB, VirusTotal and Shodan keys saved for Advanced
  Web Scanner. Previously these checks never ran.
- The connection check no longer reports working HTTPS sites as unreachable, and
  Check IP reads web server banners on ports 443 and 8443 again.
- Steganography can read back images saved with the spread strategy.
- CIDR Calculator no longer freezes on large networks such as /8.
- Text Hasher no longer stops with an error on SHAKE algorithms.

### Removed

- HTTP Inspector, Tech Detector, CMS Audit and Web Security Tools, replaced by
  Site Passport. File exposure is now judged by content, so sites that answer
  every path with status 200 no longer produce false findings.
- Bigbase and MapMyFitness contact sources, which had no lookup route.
- Google operators `cache:`, `info:`, `link:` and `phonebook:`, which Google
  has discontinued.

## [3.0.0] - 2026-11-30

The first stable 3.0 release. It includes everything from 3.0.0-rc.1 plus the
changes below.

### Added

- Windows portable build: download one archive, extract it anywhere and run
  `Laitoxx.exe`. Python is not required. Every build is checked on a clean
  Windows machine, inside a folder with spaces and Cyrillic letters, before it
  is published: themes, translations, Lua plugins, saving data, the main window
  and the built-in browser must all work.
- Minecraft Nickname Search: account and skin history, servers where the player
  was seen, capes, bans on supplied panels, store purchases, linked Discord
  accounts and possible alternative accounts. Linked accounts are searched only
  after confirmation.
- HTML and PDF report export for every tool, the main output and Lua plugins.
  Each kind of report has its own design. Reports carry the Laitoxx star logo
  and links to the project website, Telegram, chat, GitHub and Boosty.
- New icon set from the open Lucide library, with its own short animation for
  every icon.
- Windows can be resized and maximised to fit any screen, and remember their
  size.

### Changed

- The interface responds immediately after start. Extra modules load only while
  the user is idle and pause as soon as they click or type; the map engine no
  longer starts in the background.
- Interface texts describe what each tool does, without technical details.
  Labels, hints, table headers and sources are written in plain words in all
  four languages.
- Safer Lua plugins: time, memory, network and file limits for every run,
  stopping from the task controls, protection against requests to local and
  private addresses, and plugins can declare which permissions they need.

### Fixed

- Domain Intelligence stopped with an error when a search started.
- Minecraft skin heads were drawn completely black for many skins.
- Icons with filled parts turned black while animating.
- Report headers could break when collected data contained special characters.

### Detailed changes

- Added a Windows portable build produced by GitHub Actions. The release
  workflow verifies themes, translations, Lua plugins and a writable data folder
  inside the packaged build before publishing it.
- Replaced the hidden web view used to prewarm maps with a background download
  of the map scripts into the shared cache. Starting and deleting that view
  blocked the interface for up to 2.9 seconds when the user returned after a
  short pause.

- Added Minecraft Nickname Search: Mojang identity with PlayerDB fallback,
  offline-mode UUID, Crafty name and skin history, server sightings from
  minecraft-statistic.net with live mcsrvstat status, declarative server profile
  checks, OptiFine/LabyMod/MinecraftCapes/Mojang capes with skin and cape
  renders, LiteBans parsing for operator-supplied panels, Tebex purchase widgets,
  DiscordSRV `linkedaccounts.json` correlation, japi.rest Discord resolution,
  server favicon hashes with Shodan InternetDB exposure, weighted alt-account
  correlation and manual pivots. Correlated accounts are searched only after
  explicit confirmation.
- Added designed HTML and PDF report export to every tool, the main output pane
  and Lua plugin runs. Each report type has its own cover, palette, motif,
  typography and tables across nine visual families; PDF output is printed by
  QtWebEngine with page numbers and running headers, with a QTextDocument
  fallback. Metadata Viewer's previously unconnected Export button now produces
  the report.
- Hardened the Lua sandbox: per-run wall-time, instruction, output, HTTP, file
  and value budgets; cancellation from the task controls; `pcall` cannot swallow
  a sandbox stop; private library copies without `string.dump`, a locked string
  metatable, no `__gc` finalizers and bounded pattern matching. HTTP requests are
  checked on every redirect hop and refuse loopback, private, link-local,
  multicast and cloud metadata destinations. Plugins cannot overwrite their own
  code or manifest, and manifests can declare `permissions` for network hosts,
  local networks and file access.
- Escaped report header text inside the stylesheet so collected data cannot
  close the style element.

- Fixed the Google OSINT menu import and image-search translation formatting
  that could terminate the GUI after an upload, edit or forensic analysis.
- Kept image and IP workers alive until completion while discarding cancelled
  results. Closing or reopening a tool, loading another image and changing its
  theme no longer access deleted Qt threads, labels or copy-button timers.
- Prepared TONgue graphs and JSON on demand in background workers. Entity and
  timeline tables now use bounded display caches and generate tooltips on demand,
  preserving full report data without allocating a widget item for every cell.
  Graph projection notices now reflect the actual displayed limits.
- Migrated all 14 bundled palettes to theme schema 2, restored Dracula colors,
  preserved explicit legacy/user colors on load, and prevented old colors from
  leaking into newly selected themes. Added cross-window palette, lifecycle,
  deferred graph and in-flight map closure regression audits.

- Added modular Lua projects with `plugin.json`, local `require`, cached modules
  and the `ltx` HTTP/JSON/configuration SDK. The editor now creates projects,
  switches source files, adds modules and validates Lua with its compiler.
  IP Lookup is a bundled modular example with its original configuration ID.
- Retained single-file plugins and host APIs. Added project path boundaries,
  manifest validation, schema defaults, OS restrictions, bounded metadata
  discovery and explicit errors for module cycles and failed provider calls.
- Unified Requests, asynchronous HTTP, HTTPX, TCP/TLS, DNS and embedded IP-map
  resources under shared routing. Existing sessions and redirects re-evaluate
  current settings; request-level proxy arguments cannot bypass the policy.
- Added separate application/plugin proxy and direct rules for domain suffixes
  and IPv4/IPv6 CIDRs. Default direct exceptions cover `.ru`, `.su`, `.cn` and a
  bundled RU/CN allocation snapshot, with an explicit disable switch.
- Protected IP-rule resolution uses cached DNS-over-HTTPS through the proxy.
  Proxy failure never triggers a direct fallback. Native scanners, external
  plugin processes and Git network fallbacks are refused while proxy routing is
  enabled. Source archive installers use the managed transport and saved rules.
- Completed English, Russian, Ukrainian and Turkish catalogs with 1107 matching
  top-level keys and matching nested theme fields. CI checks static lookups and
  format placeholders, plus plugin execution/editor and local proxy transports.
- Replaced the L brand with an inverted vector pentagram, two points upward and
  LTX lettering; regenerated the Windows icon. Added the supplied translucent
  splash background with readable logs and missing/corrupt-image fallback.
- Added [plugin](PLUGINS.md) and [network](NETWORKING.md) guides, refreshed README,
  recorded allocation provenance and licenses, pinned HTTPX SOCKS/HTTP2 support,
  and ignored new `/docs/` files without removing existing tracked documents.

- Phone OSINT now presents offline number metadata above source checks, with a
  native region/city map, territory currency, weather and possible local times.
  Unknown cities stay unknown; public geographic requests are bounded and cached.
- Removed decorative/restatement comments and emoji from authored display text.
  Remaining rationale comments use the first person; CI checks the format.
- Optimized HTML parsing, InternetDB requests, graph normalization, portrait
  downloads, rail-fence traversal, text substitutions and rainbow hash chains.
  Logical and programmatic changes, equivalence checks and local timings are
  documented in [tool optimizations](docs/TOOL_OPTIMIZATIONS.md).

- Added 26 public phone and 23 email source routes with bounded HTML/JSON parsing,
  explicit found/no-data/unchecked states, evidence URLs and honest failure reasons.
- Added phone/email workspaces with source selection, status filtering, background
  profile portraits, DNS details, cancellation and JSON export. Menu, graph actions
  and Smart Paste use the new windows; themes and energy-saving policy are retained.
- Numeric Telegram IDs in TONgue now query Telegram Gifts and count indexed sent
  gifts, reporting incomplete counts as lower bounds. See
  [contact lookup](docs/CONTACT_LOOKUP.md) for source coverage and limits.

- Reworked graph auto-correlation around exact indexed identifiers, explicit
  evidence, temporal bounds and individually selectable, idempotent suggestions.
- Added bounded TON incoming/outgoing path discovery, direct jetton destinations,
  public Tonkeeper/TonAPI labels and sourced CoinGecko service countries. New
  filters, exact amounts, message deduplication, coverage and final export support.
- Tightened Gift/NFT ambiguity handling and Username OSINT evidence attribution:
  public profile links, stable IDs and explicit association verdicts replace
  same-person claims based on handles and avatars. See
  [evidence correlation](docs/EVIDENCE_CORRELATION.md) for scope and controls.

- Refreshed secondary workspaces: Theme Editor, relationship graph editor,
  TONgue, CogniPass, Masscan, Web Crawler, Advanced Web Scanner and Steganography.
  Shared headers, panels, tabs, vector actions and scrollbars use the active theme.
- Added a Visual effects settings page with a master switch, 11 independent
  controls and an interactive preview. New effects include button press ripples,
  focus pulses, sliding tab indicators and theme-colored header gradients.
  Settings persist separately from color themes; energy saving temporarily
  suspends them without changing individual choices.
- Made theme-editor columns resizable and long utility controls scrollable.
  Debounced live preview, color swatches and cancellation now work with both
  Settings and the main window, including closing with a pending preview.
- Split graph toolbars into compact rows. Theme and effect changes preserve
  graph node positions, selection, filters and camera; panel opacity supports
  hex colors and survives energy-saving toggles.

- Assigned distinct SVG icons to all 28 built-in tools and added short semantic
  hover gestures: ringing phone, opening envelope, radar sweep, unlocking padlock,
  fingerprint scan and others. Command results, Smart Paste and graph tool menus
  animate only the hovered control; gestures stop after 800 ms or on leaving.
- Expanded energy-saving mode with immediate switching for open windows: stop
  animations, release wallpaper decoders, remove shadows and transparency,
  simplify graph nodes/edges and apply zoom immediately. Visible logs update in
  larger batches; hidden logs keep bounded text without layout work.
- Refreshed the desktop workspace with an ink/lavender default theme, clearer
  navigation, tool cards and localized workspace/status headings.
- Replaced decorative emoji in navigation, graph menus, image controls,
  username categories and status labels with original, theme-aware SVG icons.
  Icons render at native screen density and use bounded caches.
- Added short hover highlights and entrance fades for commands/activity rows.
  Effects stop when hidden, release their temporary surfaces, and respect
  performance mode.
- Added a compact startup window with actual stage progress, bounded live logs,
  cancellation and visible error details. Network/update checks run in the
  background after the workspace opens; update confirmation is now graphical.
  Windows users can double-click `start.pyw` to launch without a console.

- Pinned all 36 direct Python dependencies and raised the minimum supported
  Python version to 3.11. Installers and entrypoints accept Python 3.11-3.14;
  runtime CI covers Python 3.11, 3.13 and 3.14. The pinned dependencies install
  and pass local GUI/core audits on standard CPython 3.14.
- Batch main-window and terminal output updates, bound queued text and document
  size, and preserve selections and scrolling while new output arrives.
- Pause background media when the application is inactive or its window is
  hidden/minimized. Energy-saving mode removes the background and blur entirely.
  Video backends are initialized only for video backgrounds, and replaced media
  are released explicitly.
- Cache color-wheel graphics by hue, size and screen density, and render the
  saturation/value field using two gradients instead of per-column drawing.
- Added offline GUI performance regression checks and a repeatable benchmark
  command documented in `docs/PERFORMANCE.md`.
- Added 120 ms cursor-anchored graph zoom, fractional wheel input, bounded zoom
  levels and automatic animation cancellation when hiding or refocusing a view.
- Cache graph nodes, fonts, colors and shapes; repaint moved edges locally and
  update only adjacent edge geometry. Overview zoom omits unreadably small
  labels while selected/target nodes retain their details.
- Pace streaming output at 16 ms with adaptive batches targeting 4 ms of text
  insertion work, leaving time for input and painting.

## [3.0.0-rc.1] - 2026-08-20

This is the first release candidate for the 3.0 series. It is a major internal
and user-facing revision; treat it as a pre-release and back up important 2.x
runtime data before upgrading.

### Added

- Added **Advanced Web Scanner**, a multi-source investigation workflow for IP
  addresses, domains, URLs, ASNs, and CVEs. It correlates DNS, RDAP,
  certificates, routing, exposure, reputation, archives, technologies, and
  vulnerabilities into evidence-aware reports, timelines, and graphs.
- Added passive integrations for sources including Cloudflare/Google DoH,
  IPinfo, RIPEstat, Shodan InternetDB, AlienVault OTX, AbuseIPDB, crt.sh, NVD,
  CISA KEV, EPSS, OSV, GitHub Advisories, Wayback, Common Crawl, LeakIX,
  HackerTarget, GreyNoise, Cert Spotter, VirusTotal, urlscan.io, and optional
  VulnCheck data. Availability depends on target type, provider state, and
  configured credentials.
- Added explicitly authorized, bounded local validation through Naabu, httpx,
  Nuclei, and an existing WPScan installation. Intrusive, fuzzing,
  brute-force, default-login, DoS, and headless Nuclei templates are excluded.
- Added **TONgue** investigations that connect Telegram identities, TON
  addresses, collectible Gifts, NFTs, ownership history, and public movements,
  with evidence persistence and graph/report exports.
- Added a dedicated **Masscan Scanner** workspace using Masscan 1.3.2, local
  banner probing, structured observations, and redistributable service
  fingerprints.
- Added **CogniPass** as a locally built targeted password generator, including
  a dedicated GUI and pinned Zig toolchain/source workflow.
- Added a structured **Web Crawler** with bounded scope, forms and endpoint
  discovery, report export, cancellation, and graph projection.
- Added **Domain Intelligence** for DNS, RDAP registration, HTTP, TLS,
  certificate, and integrated subdomain evidence.
- Added **IOC Extractor** for IP addresses, domains, URLs, email addresses,
  phone numbers, hashes, JWTs, and usernames.
- Added a full **Steganography** workspace with encode/extract/inspect flows,
  capacity checks, multiple image strategies, checksummed payload containers,
  and authenticated/encrypted payload support.
- Added **Text Cipher**, providing 86 local encodings, ciphers, text
  transformations, number/date/color conversions, hashes, and symbol codecs.
- Added reusable execution controls, structured report export, graph schemas,
  relationship suggestions, and additional native graph layouts.
- Added a command palette, modular task/input controllers, dedicated windows
  for new investigation workflows, and runtime audits for core, GUI, workers,
  providers, Web OSINT, TONgue, text transforms, and steganography.
- Added bundled immutable resources, a generated third-party notices index, and
  provenance-preserving fingerprint datasets.

### Changed

- Reorganized the application around a feature-oriented `src` architecture:
  `app` assembles the program, `core` owns shared infrastructure, `features`
  owns domain logic, `interfaces.gui` owns presentation, and `shared` owns
  reusable execution/report/graph primitives.
- Converted the tool registry to declarative import paths with lazy handler
  resolution. Optional feature imports no longer need to succeed during GUI
  startup.
- Split large GUI classes into focused views, controllers, contexts, widgets,
  and feature services. Long-running business logic now returns structured
  reports instead of being owned by Qt threads.
- Reworked Username OSINT with a 500+ site catalog, quick/standard/full modes,
  provider validation and health history, inference, nickname generation,
  avatar handling, digital-portrait output, and graph integration.
- Reworked Image Search and forensic image analysis into modular services and
  UI components.
- Reworked the graph editor with native node/edge rendering, layout tools,
  styling, selection, imports, properties, analysis actions, and undoable
  commands.
- Reworked Lua plugins around discovery, typed plugin metadata, restricted
  execution, configuration dialogs, syntax tooling, and explicit host APIs for
  graph, username, and application services.
- Moved writable settings, cache, reports, graphs, logs, themes, and tool data
  out of the repository into the platform application-data directory. Added
  `LAITOXX_DATA_DIR` as an override.
- Moved translations to JSON resource catalogs and expanded translation
  coverage for the modular GUI.
- Centralized HTTP, TLS trust, proxy, DNS, and socket policy. SOCKS-protected
  sessions now block accidental direct DNS/TCP access from compatible Python
  paths.
- Updated startup to require the project virtual environment, preserve the
  `src` import path, tolerate ZIP snapshots without Git metadata, and apply Git
  updates only through fast-forward pulls.
- Replaced the previous Text Transformer entry with the broader Text Cipher
  workspace.
- Replaced standalone legacy subdomain discovery with verified subdomain
  evidence inside Domain Intelligence.

### Installer and dependency changes

- Constrained supported Python versions to 3.10-3.13. Python 3.14 is rejected
  with an explicit compatibility explanation.
- Updated Linux/macOS and Windows installers to create `venv`, install all
  declared Python requirements, and fail with a non-zero status when a required
  component group cannot be installed.
- Added pinned, SHA-256-verified standalone installers for Nuclei 3.11.0,
  httpx 1.10.0, and Naabu 2.6.1. Go, winget, and a system package manager are
  not required for these binaries.
- Added a pinned CogniPass build from commit
  `1062c39102a8868e2a48a7496047eb24497d67bd` using `ziglang==0.13.0.post1`,
  including archive verification and a Git fallback.
- Added a verified Masscan 1.3.2 source build with explicit checks for `make`
  and a C compiler, safe extraction, bounded build parallelism, and actionable
  platform-specific error messages.
- Kept WPScan optional because its official CLI has no standalone binary and
  requires Ruby/native dependencies. Existing installations are detected from
  `PATH`.
- Removed unused or replaced dependencies from the mandatory set, including
  the Python Nmap wrapper, Selenium, Scapy, Torpy, Faker, fake-useragent,
  python-whois, and several legacy UI/data packages. Added cryptography,
  PyCryptodome, NumPy, OpenCV headless, and system trust-store integration for
  the new local analysis paths.
- Added dependency/license verification scripts and bundled third-party license
  texts for declared distributions and external fingerprint sources.

### Security, privacy, and evidence handling

- Active scanning is opt-in per scan and remains bounded by target, port,
  request, concurrency, and timeout controls.
- Local scanners are disabled while proxy protection is active rather than
  risking a route bypass.
- Added safe archive extraction, published checksum validation, pinned source
  revisions, atomic executable replacement, and post-install version probes.
- Added evidence timestamps, expiry, source attribution, confidence states, and
  partial-provider outcomes. Historical or indexed observations are not
  promoted to confirmed live exposure without current validation.
- Added shared-edge/CDN classification and bounded pivot expansion to reduce
  false ownership correlations and graph explosions.
- Redacted raw leaked credential values and raw service banners from persisted
  Advanced Web Scanner reports.
- Restricted Lua plugin globals; direct `io`, `os`, `debug`, `loadfile`, and
  `dofile` access is not exposed by the 3.0 sandbox.

### Fixed

- Installers no longer continue to a misleading “Installation complete” result
  after failed Python packages, CogniPass builds, scanner downloads, or Masscan
  builds.
- Masscan installation no longer imports GUI/settings modules as a side effect,
  so compiler checks can run before application data directories are writable.
- Missing build tools, compilers, unsupported platforms, failed checksums,
  permissions/security blocks, and failed version probes now retain distinct,
  actionable error messages.
- Long-running GUI work now uses shared cancellation, pause, progress, stream,
  and error contracts, reducing thread-lifecycle and stale-result failures.
- Provider failures and rate limits preserve valid partial evidence instead of
  discarding the whole investigation.

### Removed or replaced

- Removed the legacy Nmap-based scanner and simple port-scanner entries in favor
  of the Masscan workspace and structured service observations.
- Removed the standalone subdomain-finder entry in favor of Domain Intelligence
  discovery and verification.
- Removed repository-owned mutable settings and acceptance-marker files; these
  now live in the platform application-data directory.
- Removed unrestricted legacy Lua execution paths in favor of the restricted
  plugin host environment.

### Known release-candidate limitations

- Python 3.14 is not supported.
- Masscan requires a local build toolchain and normally needs elevated/raw-packet
  privileges at runtime. Windows additionally needs an Npcap-compatible driver.
- WPScan must be installed separately when WordPress-specific local validation
  is required.
- Online enrichment remains subject to provider credentials, quotas, target
  coverage, and availability. Reports deliberately preserve `no_data`,
  `rate_limited`, `unavailable`, and partial states.

## Previous releases

The public 2.x release notes remain available in the repository history. Git
tags include `2.3.2`, `2.3.1`, and earlier releases.

[Unreleased]: https://github.com/laitoxx/Laitoxx-Multi-Tool/compare/v3.1.0...HEAD
[3.1.0]: https://github.com/laitoxx/Laitoxx-Multi-Tool/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/laitoxx/Laitoxx-Multi-Tool/compare/2.3.2...v3.0.0
[3.0.0-rc.1]: https://github.com/laitoxx/Laitoxx-Multi-Tool/compare/2.3.2...3.0.0-rc.1
