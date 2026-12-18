from __future__ import annotations

import json
import os

import pytest

from laitoxx.app.plugins.packages import create_project, inside, read_manifest, save_project, validate_manifest


def test_inside_resolves_relative_paths(tmp_path):
    assert inside(tmp_path, "lib/a.lua") == (tmp_path / "lib" / "a.lua").resolve()


@pytest.mark.parametrize("relative", ["../escape.lua", "lib/../../escape.lua"])
def test_inside_rejects_parent_traversal(tmp_path, relative):
    with pytest.raises(ValueError, match="escapes"):
        inside(tmp_path / "root", relative)


def test_inside_rejects_absolute_paths(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(ValueError):
        inside(root, str((tmp_path / "other.lua").resolve()))


def test_inside_rejects_symlink_escape(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        os.symlink(outside, root / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable on this system")
    with pytest.raises(ValueError):
        inside(root, "link/secret.txt")


def test_minimal_manifest_is_valid():
    data = {"id": "probe"}
    assert validate_manifest(data) is data


@pytest.mark.parametrize(
    "data",
    [
        [],
        {},
        {"id": ""},
        {"id": "-dash"},
        {"id": "a" * 81},
        {"id": "x", "name": 1},
        {"id": "x", "entry": "../main.lua"},
        {"id": "x", "entry": "main.py"},
        {"id": "x", "type": "exploit"},
        {"id": "x", "supported_os": "Linux"},
        {"id": "x", "supported_os": ["BeOS"]},
        {"id": "x", "permissions": {"filesystem": "all"}},
        {"id": "x", "config_schema": {"key": "a"}},
        {"id": "x", "config_schema": [{"label": "no key"}]},
        {"id": "x", "config_schema": [{"key": "a"}, {"key": "a"}]},
    ],
)
def test_invalid_manifests_are_rejected(data):
    with pytest.raises(ValueError):
        validate_manifest(data)


def test_absolute_entry_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        validate_manifest({"id": "x", "entry": str((tmp_path / "main.lua").resolve())})


def _write_project(root, manifest, files):
    root.mkdir()
    (root / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    for name, source in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    return root / "plugin.json"


def test_read_manifest_builds_metadata(tmp_path):
    manifest = _write_project(
        tmp_path / "probe",
        {"id": "probe", "name": "Probe", "entry": "src/main.lua", "permissions": {"network": False}},
        {"src/main.lua": "return function() end"},
    )
    meta = read_manifest(manifest)
    assert meta.id == "probe"
    assert meta.name == "Probe"
    assert meta.root_path == str(manifest.parent.resolve())
    assert meta.manifest_path == str(manifest.resolve())
    assert meta.filepath == str((manifest.parent / "src" / "main.lua").resolve())
    assert meta.permissions.network is False


def test_read_manifest_requires_entry_file(tmp_path):
    manifest = _write_project(tmp_path / "probe", {"id": "probe"}, {})
    with pytest.raises(ValueError, match="entry"):
        read_manifest(manifest)


def test_read_manifest_rejects_oversized_files(tmp_path):
    manifest = _write_project(tmp_path / "probe", {"id": "probe", "description": "a" * 130_000}, {"main.lua": ""})
    with pytest.raises(ValueError, match="128 KB"):
        read_manifest(manifest)


def test_create_project_scaffolds_files(tmp_path):
    meta = create_project(tmp_path / "proj", {"id": "proj", "supported_os": ["Linux"]})
    root = tmp_path / "proj"
    assert meta.id == "proj"
    assert meta.supported_os == ["Linux"]
    assert {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()} == {
        "plugin.json",
        "main.lua",
        "lib/normalize.lua",
    }
    with pytest.raises(FileExistsError):
        create_project(root, {"id": "proj"})


def test_create_project_rejects_invalid_id_without_side_effects(tmp_path):
    with pytest.raises(ValueError):
        create_project(tmp_path / "bad", {"id": "../bad"})
    assert not (tmp_path / "bad").exists()


def test_save_project_writes_every_buffer(tmp_path):
    meta = create_project(tmp_path / "proj", {"id": "proj"})
    manifest = json.loads((tmp_path / "proj" / "plugin.json").read_text(encoding="utf-8"))
    manifest["name"] = "Renamed"
    save_project(meta.root_path, {
        "plugin.json": json.dumps(manifest),
        "main.lua": "return function() return 1 end",
        "lib/extra.lua": "return {}",
    })
    root = tmp_path / "proj"
    assert json.loads((root / "plugin.json").read_text(encoding="utf-8"))["name"] == "Renamed"
    assert (root / "main.lua").read_text(encoding="utf-8") == "return function() return 1 end"
    assert (root / "lib" / "extra.lua").read_text(encoding="utf-8") == "return {}"
    assert not [path for path in root.iterdir() if path.name.startswith(".ltx-save-")]


def test_save_project_requires_entry(tmp_path):
    meta = create_project(tmp_path / "proj", {"id": "proj"})
    with pytest.raises(ValueError, match="Entry"):
        save_project(meta.root_path, {"plugin.json": json.dumps({"id": "proj"})})


def test_save_project_rejects_escaping_paths_before_writing(tmp_path):
    meta = create_project(tmp_path / "proj", {"id": "proj"})
    original = (tmp_path / "proj" / "main.lua").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        save_project(meta.root_path, {
            "plugin.json": json.dumps({"id": "proj"}),
            "main.lua": "return nil",
            "../evil.lua": "return nil",
        })
    assert not (tmp_path / "evil.lua").exists()
    assert (tmp_path / "proj" / "main.lua").read_text(encoding="utf-8") == original
