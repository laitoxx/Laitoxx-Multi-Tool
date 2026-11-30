import ipaddress
import re
from urllib.parse import quote


def build_proxy_url(cfg: dict) -> str:
    if not cfg or not cfg.get("enabled"):
        return ""
    host = str(cfg.get("host", "")).strip()
    port = str(cfg.get("port", "")).strip()
    if not host or not port:
        return ""
    if not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError("Proxy port must be between 1 and 65535")
    try:
        address = ipaddress.ip_address(host.strip("[]"))
        host = f"[{address}]" if address.version == 6 else str(address)
    except ValueError:
        host = host.rstrip(".").encode("idna").decode("ascii")
        if len(host) > 253 or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) for label in host.split(".")):
            raise ValueError("Proxy host must be a valid hostname or IP address") from None
    scheme = str(cfg.get("type", "http")).lower()
    if scheme not in {"http", "https", "socks5", "socks5h"}:
        raise ValueError("Unsupported proxy type")
    if scheme == "socks5":
        scheme = "socks5h"
    username = str(cfg.get("username", ""))
    password = str(cfg.get("password", ""))
    credentials = f"{quote(username, safe='')}:{quote(password, safe='')}@" if username or password else ""
    return f"{scheme}://{credentials}{host}:{port}"


def build_proxies(cfg: dict) -> dict | None:
    url = build_proxy_url(cfg)
    return {"http": url, "https": url} if url else None


def load_settings_proxy() -> dict | None:
    try:
        from .app_settings import settings

        return settings.proxy
    except Exception:
        return None
