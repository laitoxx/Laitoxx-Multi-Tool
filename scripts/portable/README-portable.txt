Laitoxx Portable - Windows x64

Extract the ENTIRE archive into a writable folder and open Laitoxx.exe.
Windows 10 version 1903 or newer / Windows 11 x64 is required.
Python and pip installation are not required.
Keep app/ and runtime/ beside Laitoxx.exe. Moving the complete folder is supported.
Personal settings, reports, graphs and logs are kept in data/ beside the launcher.
Do not run directly inside a ZIP viewer. No administrator access is needed for the GUI.

Laitoxx.exe --self-test runs local diagnostics and writes data/portable-check.json.
Startup errors are recorded in data/logs/portable-launch.log.
The diagnostics exercise imports, native libraries, tool discovery, GUI and WebEngine.

Included: private CPython, all Windows requirements and their transitive packages,
Qt/WebEngine resources, Lua, native libmagic, Binwalk signature scanning, OCR models,
Nuclei templates, Nuclei, httpx, Naabu, Masscan and baseline-x64 CogniPass.
Runtime metadata and versions are listed in build-manifest.json and assets.lock.json.
Upstream licenses and portable compatibility patches are shipped with the application.
Native Python hosts explicitly enable UTF-8 for Windows libraries and Cyrillic paths.

External constraints:
- Masscan raw-packet scanning needs a separately installed Npcap driver and the
  required system privileges. A kernel driver cannot be made portable by copying DLLs.
- WPScan is an optional Ruby integration and is not part of this Windows bundle.
- Binwalk signature scanning is included; POSIX external extraction is unavailable.
- Web services require Internet access and, where applicable, your own API keys.
- Windows system components and drivers remain supplied by Windows.

Update by extracting a new release into a new folder and transferring data/.
Source Git updates are disabled for portable builds.
