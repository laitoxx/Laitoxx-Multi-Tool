# Windows portable build

The portable release uses a private CPython runtime and real package files. It preserves
`app/src/laitoxx`, resource paths, translations, Lua modules, package metadata and native
DLL layouts. It does not use the legacy `laitoxx_build.spec`.

The builder must run with a supported x64 CPython installed on Windows and the project's
dependencies installed in its virtual environment. It copies the dependency closure
from distribution RECORD files, not the entire development environment. Installed
versions must satisfy requirements.txt. Transitive versions are recorded in the manifest.
Python's `._pth` isolates imports from system Python, user site-packages and PYTHONPATH.
See [Python's Windows distribution documentation](https://docs.python.org/3.13/using/windows.html#finding-modules).

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m pip install -r scripts/portable/requirements-build.txt
.\venv\Scripts\python.exe scripts/install_scanner_binaries.py --dest cache/portable-tools
.\venv\Scripts\python.exe scripts/install_masscan.py --dest cache/portable-tools
.\venv\Scripts\python.exe scripts/install_cognipass.py --dest cache/portable-tools --cpu baseline
.\venv\Scripts\python.exe scripts/install_grammpars.py --dest cache/portable-tools
.\venv\Scripts\python.exe scripts/build_portable.py
```

The output defaults to `dist/Laitoxx-Portable-Windows-x64`. The builder refuses to overwrite
an existing directory. Use `--output` to select a new path. Downloads in
`scripts/portable/assets.lock.json` are verified with SHA-256 and cached locally.
The launcher is compiled with the Windows .NET Framework compiler. Windows 10/11 includes
the .NET Framework 4.x runtime; no separate Python or development tools are needed to run it.

Run `Laitoxx.exe --self-test` and inspect `data/portable-check.json` before creating the ZIP.
For the complete local regression suite, run:

```powershell
.\venv\Scripts\python.exe scripts/validate_portable.py dist/Laitoxx-Portable-Windows-x64
```

The validator sanitizes PATH, supplies invalid Python/Qt environment paths and launches from
the Windows directory. It exercises both the real Windows Qt plugin and offscreen widgets.
It records bounded subprocess results and logs. To test relocation, move the entire bundle
to a path containing spaces and Cyrillic characters, then validate that directory.

Create the ZIP after validation:

```powershell
.\venv\Scripts\python.exe scripts/build_portable.py --archive-only
```

The ZIP excludes mutable `data/` and Python bytecode. A SHA-256 sidecar accompanies it.
The complete folder can be renamed or moved. Runtime settings, reports and logs live in
`data/`; Git source updates are disabled. A writable extraction location is required.

## Compatibility adjustments

- CPython standard library, Tcl/Tk, Qt plugins, WebEngine child process, resources and
  locales are retained. Child Python processes inherit the same isolated module paths.
- Small native `python.exe`/`pythonw.exe` hosts call the public `Py_Main` API from the
  original Python DLL. Their manifests enable the Windows UTF-8 process code page.
  This fixes libmagic and Tesseract loading from Cyrillic paths, requires Windows 10
  1903 or newer, and avoids modifying the signed upstream Python DLLs. See
  [Microsoft's UTF-8 process manifest documentation](https://learn.microsoft.com/en-us/windows/apps/design/globalizing/use-utf8-code-page).
- `sitecustomize` configures DLL directories, portable paths and native tool discovery
  before application imports. Windowless startup logs stdout/stderr to a real file.
- The original PyPI Binwalk 2.1.0 package is incomplete. The Windows bundle uses upstream
  v2.3.4 with `imp.load_source` replaced by `importlib` and POSIX extraction disabled.
  The application's signature-scanning API is exercised against a real PNG fixture.
- python-magic retains its existing Python version and gains an x64 libmagic DLL and
  magic database from python-magic-bin. See the [upstream Windows instructions](https://pypi.org/project/python-magic/).
- OCR models and Nuclei templates are included locally. CogniPass uses `--cpu baseline`
  instead of the installer's machine-specific default.

## Platform limits

Masscan's raw-packet mode still requires an installed Npcap driver and suitable privileges.
Drivers cannot be installed by merely unpacking a portable directory. WPScan is an optional
Ruby integration and is not included. Binwalk external POSIX extraction is not supported.
Online services still need connectivity and the user's own credentials. No developer
settings, cached investigations, credentials or arbitrary installed Lua plugins are copied.
