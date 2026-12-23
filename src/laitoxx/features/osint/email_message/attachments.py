from __future__ import annotations

import hashlib
import io
import zipfile
from email.message import Message

from .parser import filename

_PROGRAMS = {
    "exe", "scr", "com", "pif", "cpl", "msi", "msix", "appx", "dll", "bat", "cmd", "ps1", "vbs", "vbe", "js", "jse", "wsf", "wsh",
    "hta", "lnk", "jar", "apk", "reg", "url", "iso", "img", "vhd", "vhdx", "one", "chm", "xll", "scf", "sh", "command", "dmg",
}
_MACROS = {"docm", "dotm", "xlsm", "xltm", "xlam", "xlsb", "pptm", "potm", "ppsm"}
_PAGES = {"html", "htm", "shtml", "xhtml", "svg", "mht"}
_DOCUMENTS = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "rtf", "jpg", "jpeg", "png", "gif", "zip", "csv", "mp4"}
# I list direction marks by code, because they are invisible and make "exe.pdf" out of "fdp.exe".
_DIRECTION = {chr(code) for code in (0x202A, 0x202B, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068)}
_VBA = "_VBA_PROJECT".encode("utf-16-le")


def _extension(name: str) -> str:
    return name.rpartition(".")[2].strip().casefold() if "." in name else ""


def _name_flags(name: str) -> list[str]:
    extension, flags = _extension(name), []
    if any(char in _DIRECTION for char in name):
        flags.append("hidden_direction")
    if extension in _PROGRAMS:
        flags.append("program")
        if name.count(".") > 1 and _extension(name.rpartition(".")[0]) in _DOCUMENTS:
            flags.append("double_extension")
    if extension in _MACROS:
        flags.append("macros")
    if extension in _PAGES:
        flags.append("page")
    return flags


def _archive(data: bytes, flags: list[str]) -> list[str]:
    # I read only the file list, so nothing from the archive is unpacked.
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()[:2000]
    except (zipfile.BadZipFile, ValueError, NotImplementedError, OSError):
        return []
    names = [entry.filename for entry in entries if not entry.is_dir()]
    if any(entry.flag_bits & 1 for entry in entries):
        flags.append("encrypted")
    if any(name.casefold().endswith("vbaproject.bin") for name in names):
        flags.append("macros")
    if any(_extension(name) in _PROGRAMS for name in names):
        flags.append("program_inside")
    return names[:100]


def describe_part(part: Message, index: int) -> dict:
    kind, name = part.get_content_type(), filename(part)
    if kind == "message/rfc822":
        nested = part.get_payload()
        data = nested[0].as_bytes() if isinstance(nested, list) and nested else b""
        name = name or "message.eml"
    else:
        data = part.get_payload(decode=True) or b""
    name = name or f"part-{index}"
    flags, files = _name_flags(name), []
    if data.startswith(b"PK"):
        files = _archive(data, flags)
        if "[Content_Types].xml" in files:
            files = []
    elif data.startswith(b"MZ") and "program" not in flags:
        flags.append("disguised")
    elif data.startswith(b"\xd0\xcf\x11\xe0") and _VBA in data:
        flags.append("macros")
    return {
        "name": name, "type": kind, "size": len(data), "inline": part.get_content_disposition() == "inline" or bool(part["Content-ID"]),
        "md5": hashlib.md5(data, usedforsecurity=False).hexdigest(), "sha256": hashlib.sha256(data).hexdigest(),
        "flags": list(dict.fromkeys(flags)), "files": files,
    }


def describe_attachments(parts: list[Message]) -> list[dict]:
    return [describe_part(part, index) for index, part in enumerate(parts[:200], 1)]
