# Third-party licenses

Laitoxx is not affiliated with the projects below. Components retain their original licenses.

## Scanner and fingerprint assets

| Component | Usage | License | Full text |
|---|---|---|---|
| Masscan 1.3.2 | Downloaded from the official source release and built locally | AGPL-3.0 | `licenses/external/masscan-AGPL-3.0.txt` |
| grammpars 0.3.0 | Downloaded from crates.io and built locally to import Telegram sessions | MIT OR Apache-2.0 | `licenses/external/grammpars-MIT.txt` |
| FingerprintHub rules | Packaged fingerprint subset | MIT | `licenses/external/fingerprinthub-MIT.txt` |
| Nuclei Templates rules | Packaged fingerprint subset | MIT | `licenses/external/nuclei-templates-MIT.txt` |
| Rapid7 Recog rules | Packaged fingerprint subset | BSD-2-Clause | `licenses/external/recog-BSD-2-Clause.txt` |
| Nerva rules | Packaged fingerprint subset | Apache-2.0 | `licenses/external/nerva-Apache-2.0.txt` |
| JA3 lists | Packaged fingerprint subset | BSD-3-Clause | `licenses/external/ja3-BSD-3-Clause.txt` |
| HASSH metadata | Packaged fingerprint subset | BSD-3-Clause | `licenses/external/hassh-BSD-3-Clause.txt` |
| Lucide icons 0.469.0 | Interface icon artwork in `resources/icons/lucide.json` | ISC | `licenses/external/lucide-ISC.txt` |

The packaged database intentionally excludes Nmap service probes, WhatWeb, Leetha, p0f and Wappalyzer-derived rows. Those sources have copyleft or NPSL terms which cannot be applied to the whole project without an explicit project-license decision.

## Network allocation data

RU/CN IPv4 and IPv6 allocations come from ipverse/rir-ip under CC0-1.0. The snapshot, URLs and SHA-256 values are recorded in `resources/network/sources.json`. Full text: `licenses/network/ipverse-CC0.txt`.

## Declared Python dependencies

| Package | Installed version | License metadata | Upstream |
|---|---:|---|---|
| aiohttp | 3.14.3 | Apache-2.0 AND MIT | https://github.com/aio-libs/aiohttp |
| aiohttp-socks | 0.12.0 | Apache-2.0 | https://github.com/romis2012/aiohttp-socks |
| beautifulsoup4 | 4.15.0 | MIT License | https://www.crummy.com/software/BeautifulSoup/bs4/download/ |
| binwalk | 2.1.0 | See bundled upstream license text | https://github.com/devttys0/binwalk |
| colorama | 0.4.6 | BSD License | https://github.com/tartley/colorama |
| dnspython | 2.8.0 | ISC | https://www.dnspython.org |
| duckdb | 1.5.6 | MIT License | https://duckdb.org/docs/stable/clients/python/overview |
| hachoir | 3.4.0 | GNU GPL v2 | https://github.com/vstinner/hachoir |
| hashid | 3.1.4 | GNU GPL | https://github.com/psypanda/hashID |
| kreuzberg | 4.10.4 | MIT | https://kreuzberg.dev/CHANGELOG/ |
| lupa | 2.8 | MIT style | https://github.com/scoder/lupa |
| mutagen | 1.48.1 | GPL-2.0-or-later | https://mutagen.readthedocs.io |
| networkx | 3.5 | BSD License | https://networkx.org/ |
| olefile | 0.47 | BSD | https://www.decalage.info/python/olefileio |
| oletools | 0.60.2 | BSD | https://github.com/decalage2/oletools |
| paketlib | 0.1.16 | MIT License |  |
| pefile | 2024.8.26 | MIT | https://github.com/erocarrera/pefile |
| pillow | 12.3.0 | MIT-CMU | https://pillow.readthedocs.io/en/stable/releasenotes/index.html |
| pdfid | 1.1.3 | MIT License | https://github.com/mlodic/pdfid |
| pyexiv2 | 2.16.0 | GPLv3 | https://github.com/LeoHsiao1/pyexiv2 |
| pymongo | 4.18.2 | Apache-2.0 | https://www.mongodb.org |
| PyQt6 | 6.11.0 | GPL-3.0-only | https://www.riverbankcomputing.com/software/pyqt/ |
| PyQt6-WebEngine | 6.11.0 | GPL-3.0-only | https://www.riverbankcomputing.com/software/pyqtwebengine/ |
| PySocks | 1.7.1 | BSD | https://github.com/Anorov/PySocks |
| python-magic | 0.4.27 | MIT | http://github.com/ahupp/python-magic |
| requests | 2.34.2 | Apache-2.0 | https://requests.readthedocs.io |
| truststore | 0.10.4 | MIT | https://truststore.readthedocs.io |
| tinytag | 2.3.2 | MIT License | https://github.com/tinytag/tinytag |
| xattr | 1.3.0 | MIT | https://github.com/xattr/xattr |
| protobuf | 7.36.2 | 3-Clause BSD License | https://developers.google.com/protocol-buffers/ |
| httpx | 0.28.1 | BSD-3-Clause | https://github.com/encode/httpx/blob/master/CHANGELOG.md |
| numpy | 2.3.5 | BSD License | https://numpy.org |
| opencv-python-headless | 5.0.0.93 | Apache 2.0 | https://github.com/opencv/opencv-python |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | https://cryptography.io/en/latest/changelog/ |
| pycryptodomex | 3.24.0 | BSD, Public Domain | https://github.com/Legrandin/pycryptodome/ |
| phonenumbers | 9.0.41 | Apache-2.0 | https://github.com/daviddrysdale/python-phonenumbers |
| Babel | 2.18.0 | BSD-3-Clause | https://github.com/python-babel/babel |
| sgp4 | 2.27 | MIT | https://github.com/brandon-rhodes/python-sgp4 |
| tzdata | 2026.5 | Apache-2.0 | https://github.com/python/tzdata/issues |
| h2 | 4.4.1 | MIT | https://github.com/python-hyper/h2/ |
| socksio | 1.0.0 | UNKNOWN | https://github.com/sethmlarson/socksio |
| Telethon | 1.46.0 | MIT | https://telethon.dev |

This inventory reports the environment used to build this repository snapshot. Wheel and system-package distributions may add their own notices; retain those notices when redistributing them.
