from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path


def install_assets(assets: dict[str, Path], bundle: Path) -> None:
    native = bundle / "runtime" / "native"
    native.mkdir(parents=True)
    with zipfile.ZipFile(assets["python_magic_bin-0.4.14-py2.py3-none-win_amd64.whl"]) as archive:
        for name in ("libmagic.dll", "magic.mgc"):
            (native / name).write_bytes(archive.read("magic/libmagic/" + name))
    resources = bundle / "app" / "resources"
    tessdata = resources / "tessdata"
    tessdata.mkdir()
    for name, path in assets.items():
        if name.endswith(".traineddata"):
            shutil.copy2(path, tessdata / name)
    shutil.copy2(assets["tessdata-LICENSE"], tessdata / "LICENSE")
    with zipfile.ZipFile(assets["nuclei-templates.zip"]) as archive:
        for item in archive.infolist():
            parts = Path(item.filename).parts[1:]
            if not parts or item.is_dir() or ".." in parts or ".github" in parts:
                continue
            target = resources / "nuclei-templates" / Path(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(item))
    install_binwalk(assets["binwalk-v2.3.4.zip"], bundle)


def install_binwalk(source: Path, bundle: Path) -> None:
    packages = bundle / "runtime" / "Lib" / "site-packages"
    with zipfile.ZipFile(source) as archive:
        for item in archive.infolist():
            prefix = "binwalk-2.3.4/src/binwalk/"
            if not item.filename.startswith(prefix) or item.is_dir():
                continue
            relative = item.filename[len(prefix):]
            target = packages / "binwalk" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            content = archive.read(item)
            if target.suffix == ".py":
                text = content.decode("utf-8")
                text = text.replace("import imp\n", "from binwalk import _portable_imp as imp\n")
                if relative == "modules/extractor.py":
                    text = text.replace("import pwd\n", "try:\n    import pwd\nexcept ImportError:\n    pwd = None\n")
                    # I disable POSIX extraction on Windows; the application uses signature scanning only.
                    text = text.replace("    def load(self):\n", "    def load(self):\n        if os.name == 'nt' and self.enabled:\n            raise ModuleException('External extraction is unavailable on Windows')\n")
                content = text.encode("utf-8")
            target.write_bytes(content)
        license_dir = bundle / "app" / "licenses" / "portable"
        license_dir.mkdir(parents=True, exist_ok=True)
        (license_dir / "binwalk-MIT.txt").write_bytes(archive.read("binwalk-2.3.4/LICENSE"))
    (packages / "binwalk" / "_portable_imp.py").write_text(
        "import importlib.util\nimport sys\n\n"
        "def load_source(name, path):\n"
        "    spec = importlib.util.spec_from_file_location(name, path)\n"
        "    module = importlib.util.module_from_spec(spec)\n"
        "    sys.modules[name] = module\n"
        "    spec.loader.exec_module(module)\n"
        "    return module\n", encoding="utf-8")
    info = packages / "binwalk-2.3.4.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: binwalk\nVersion: 2.3.4\n", encoding="utf-8")
    (info / "portable-patches.json").write_text(json.dumps({
        "upstream_tag": "v2.3.4", "patches": ["Python 3.12+ importlib loader", "Windows signature-only support"]
    }, indent=2), encoding="utf-8")
