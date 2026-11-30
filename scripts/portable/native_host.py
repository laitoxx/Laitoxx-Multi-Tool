from __future__ import annotations

import ctypes
import subprocess
import sys
from pathlib import Path


def embed_manifest(executable: Path, manifest: Path) -> None:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.BeginUpdateResourceW.argtypes = [ctypes.c_wchar_p, ctypes.c_bool]
    kernel.BeginUpdateResourceW.restype = ctypes.c_void_p
    kernel.UpdateResourceW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                      ctypes.c_ushort, ctypes.c_void_p, ctypes.c_uint]
    kernel.UpdateResourceW.restype = ctypes.c_bool
    kernel.EndUpdateResourceW.argtypes = [ctypes.c_void_p, ctypes.c_bool]
    kernel.EndUpdateResourceW.restype = ctypes.c_bool
    handle = kernel.BeginUpdateResourceW(str(executable), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    raw = manifest.read_bytes()
    buffer = ctypes.create_string_buffer(raw)
    if not kernel.UpdateResourceW(handle, 24, 1, 1033, buffer, len(raw)):
        error = ctypes.WinError(ctypes.get_last_error())
        kernel.EndUpdateResourceW(handle, True)
        raise error
    if not kernel.EndUpdateResourceW(handle, False):
        raise ctypes.WinError(ctypes.get_last_error())


def build_hosts(runtime: Path) -> None:
    support = Path(__file__).resolve().parent
    library = Path(sys.base_prefix) / "libs" / "python3.lib"
    for windowed in (False, True):
        output = runtime / ("pythonw.exe" if windowed else "python.exe")
        command = [sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu", "-municode", "-O2",
                   "-Wl,--subsystem,windows" if windowed else "-Wl,--subsystem,console", str(support / "python_host.c"), str(library),
                   "-lshell32", "-o", str(output)]
        if windowed:
            command.append("-DPORTABLE_WINDOWED")
        subprocess.run(command, check=True)
        embed_manifest(output, support / "python_host.manifest")
