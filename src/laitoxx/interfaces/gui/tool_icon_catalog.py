import re

TOOL_ICONS = {
    "Check IP": "ip-pin",
    "Domain Intelligence": "domain",
    "Email OSINT": "mail",
    "Email Analyzer": "mail-open",
    "Phone OSINT": "phone",
    "Telegram Worker": "send",
    "Person Search": "id-card",
    "Database search": "database",
    "Check MAC-address": "chip",
    "Google Osint": "search",
    "Search Nick": "user-scan",
    "Web Crawler": "crawler",
    "Image Search": "camera",
    "IOC Extractor": "filter",
    "TONgue": "wallet",
    "Minecraft Nickname Search": "gaming",
    "Masscan Scanner": "radar",
    "Site Passport": "shield",
    "JWT Analyzer": "token",
    "Advanced Web Scanner": "shield-scan",
    "Text Hasher": "hash",
    "Hash Identifier": "hash-search",
    "Rainbow Table Gen": "table",
    "Text Cipher": "lock",
    "Password Generator": "key",
    "Regex Tester": "regex",
    "CIDR Calculator": "subnet",
    "Metadata Viewer": "file-info",
    "Steganography": "image-hidden",
    "CogniPass": "fingerprint",
}


def tool_icon(tool: str, fallback: str = "plugin") -> str:
    if tool in TOOL_ICONS:
        return TOOL_ICONS[tool]


    for pattern, name in (
        (r"phone|telephone|mobile|телефон|номер", "phone"),
        (r"e.?mail|почт|пошт", "mail"),
        (r"domain|домен", "domain"),
        (r"\bip\b", "ip-pin"),
        (r"ioc|extract", "filter"),
        (r"github|gitlab|code", "code"),
        (r"leak|database|баз", "database"),
        (r"image|photo|изображ|фото", "camera"),
        (r"username|nick|profile", "user-scan"),
    ):
        if re.search(pattern, tool, re.IGNORECASE):
            return name
    return fallback


# I give every icon its own gesture; names without an entry still animate through the default pop.
ICON_MOTIONS = {
    "activity": "draw", "app-window": "pop", "brand": "spin", "briefcase": "bounce", "calendar": "page", "camera": "flash",
    "car": "slide", "check": "draw", "chevron": "slide", "chip": "scan", "clipboard": "page", "clock": "turn", "close": "turn",
    "cloud": "bounce", "code": "type", "command": "turn", "copy": "stack", "crawler": "crawl", "dashboard": "scan",
    "database": "data", "domain": "orbit", "edit": "tilt", "exit": "launch", "external": "launch", "eye": "blink",
    "file-info": "page", "filter": "filter", "fingerprint": "scan", "folder": "bounce", "gaming": "shake", "globe": "orbit",
    "graph": "connect", "hash": "hash", "hash-search": "search", "heart": "beat", "id-card": "scan", "image": "flash",
    "image-hidden": "reveal", "info": "pop", "ip-pin": "locate", "key": "turn", "layers": "stack", "leak": "data",
    "link": "tilt", "lock": "shake", "mail": "bounce", "mail-open": "page", "message": "bounce", "minus": "pulse", "music": "tilt",
    "palette": "orbit", "phone": "ring", "play": "slide", "plugin": "plug", "plus": "pop", "radar": "radar",
    "refresh": "spin", "regex": "type", "save": "draw", "send": "launch", "search": "search", "settings": "adjust", "shield": "check",
    "shield-scan": "scan", "star": "spin", "star-filled": "pop", "stop": "pulse", "subnet": "connect", "table": "data",
    "terminal": "type", "token": "turn", "transfer": "transfer", "trash": "shake", "user": "bounce", "user-scan": "scan",
    "wallet": "transfer", "warning": "shake", "window": "pop",
}


def motion_for(name: str | None) -> str:
    return ICON_MOTIONS.get(name or "", "pop")
