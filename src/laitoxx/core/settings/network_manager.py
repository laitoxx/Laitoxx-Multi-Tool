from __future__ import annotations

import ipaddress
import os
import socket
import threading

import requests

from .network_context import FORCE_PROXY, SCOPE, connection_scope
from .network_context import network_scope as network_scope
from .network_guards import NetworkGuards
from .network_policy import Route, RoutingPolicy, hostname
from .proxy_config import build_proxies as build_proxies
from .proxy_config import build_proxy_url, load_settings_proxy

_lock = threading.RLock()
_originals = {name: getattr(socket, name) for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "create_connection")}
_originals.update({"socket_" + name: getattr(socket.socket, name) for name in ("connect", "connect_ex", "sendto")})
_original_init, _original_send = requests.Session.__init__, requests.Session.send
_state = {"active": False, "proxy_url": "", "proxy_type": "http", "proxy_host": "", "proxy_addresses": (), "generation": 0}
_policy = None
_guards = NetworkGuards(_state, _originals)
_ENV_KEYS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def route(url, scope=None, *, resolve=True):
    host = hostname(url)
    if not host:
        raise ValueError("Network destination has no host")
    if not _state["active"]:
        return Route(False, "proxy disabled")
    if FORCE_PROXY.get():
        return Route(True, "protected DNS")
    scope = scope or SCOPE.get()
    addresses = ()
    try:
        addresses = (str(ipaddress.ip_address(host)),)
    except ValueError:
        if resolve and _policy.needs_addresses(host, scope):
            from .network_dns import protected_addresses
            addresses = protected_addresses(host)
    return _policy.decide(host, scope, addresses)


def _init_session(self, *args, **kwargs):
    _original_init(self, *args, **kwargs)
    self.trust_env = False
    from .network_tls import apply_system_trust
    apply_system_trust(self)


def _send(self, request, **kwargs):
    if not request.url.startswith(("https://", "http://")):
        raise requests.exceptions.InvalidSchema("Only HTTP and HTTPS requests are supported")
    request.headers.pop("Proxy-Authorization", None)
    selected = route(request.url, getattr(self, "network_scope", None))
    kwargs["proxies"] = {"http": _state["proxy_url"], "https": _state["proxy_url"]} if selected.proxy else {}
    if kwargs.get("timeout") is None:
        kwargs["timeout"] = 30
    # I decide again in send so redirects and previously created sessions obey current settings.
    with connection_scope(hostname(request.url), selected.addresses, direct=not selected.proxy):
        return _original_send(self, request, **kwargs)


requests.Session.__init__, requests.Session.send = _init_session, _send
_shared_session = requests.Session()


def get_session():
    return _shared_session


def new_session(*, scope=None):
    session = requests.Session()
    session.network_scope = scope
    return session


class NetworkManager:
    @staticmethod
    def apply(proxy_cfg=None):
        global _policy
        cfg = proxy_cfg if proxy_cfg is not None else load_settings_proxy() or {}
        policy = RoutingPolicy(cfg.get("routing"))
        active = bool(cfg.get("enabled"))
        proxy_url = build_proxy_url(cfg)
        if active and not proxy_url:
            raise ValueError("Proxy is enabled but host or port is missing")
        host = hostname(cfg.get("host", ""))
        addresses = ()
        if active:
            try:
                addresses = (str(ipaddress.ip_address(host)),)
            except ValueError:
                pass
        with _lock:
            _policy = policy
            _state.update(active=active, proxy_url=proxy_url, proxy_host=host, proxy_addresses=addresses,
                          proxy_type=cfg.get("type", "http").lower(), generation=_state["generation"] + 1)
            _shared_session.proxies.clear()
            for key in _ENV_KEYS:
                if active:
                    os.environ[key] = proxy_url
                else:
                    os.environ.pop(key, None)
            if active:
                _guards.install_dns()
                _guards.install_socket()
            else:
                _guards.remove_dns()
                _guards.remove_socket()
        from .network_dns import clear_dns_cache
        clear_dns_cache()

    get_session = staticmethod(get_session)
    route = staticmethod(route)

    @staticmethod
    def is_active():
        return bool(_state["active"])

    @staticmethod
    def proxy_url():
        return _state["proxy_url"]

    @staticmethod
    def status():
        return dict(_state)


def create_connection(address, timeout=10, **kwargs):
    from .network_tcp import connect
    return connect(address, timeout, **kwargs)


def make_aiohttp_session(**kwargs):
    from .network_aiohttp import ManagedAsyncSession
    return ManagedAsyncSession(**kwargs)


def make_aiohttp_connector():
    from .network_aiohttp import direct_connector
    return direct_connector()


def aiohttp_proxy_url():
    return None


def make_httpx_client(**kwargs):
    from .network_httpx import make_client
    return make_client(**kwargs)
