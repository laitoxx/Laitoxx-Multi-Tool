import asyncio
import socket
from urllib.parse import urlsplit

import aiohttp
from aiohttp.abc import AbstractResolver
from multidict import CIMultiDict
from yarl import URL

from .network_context import connection_scope
from .network_policy import hostname
from .tls import trusted_ssl_context


class ManagedResolver(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_INET):
        rows = await asyncio.to_thread(socket.getaddrinfo, host, port, family, socket.SOCK_STREAM)
        return [{"hostname": host, "host": row[4][0], "port": port, "family": row[0],
                 "proto": row[2], "flags": socket.AI_NUMERICHOST} for row in rows]

    async def close(self):
        pass


def direct_connector():
    return aiohttp.TCPConnector(ssl=trusted_ssl_context(), resolver=ManagedResolver(), use_dns_cache=False)


class RequestContext:
    def __init__(self, coroutine):
        self.coroutine = coroutine
        self.response = None

    def __await__(self):
        return self.coroutine.__await__()

    async def __aenter__(self):
        self.response = await self.coroutine
        return self.response

    async def __aexit__(self, *_args):
        self.response.release()
        await self.response.wait_for_close()


class ManagedAsyncSession:
    def __init__(self, **kwargs):
        self.headers = CIMultiDict(kwargs.pop("headers", {}))
        self.auth = kwargs.pop("auth", None)
        self.options = kwargs
        self.options.pop("connector", None)
        self.options["trust_env"] = False
        self.options.setdefault("timeout", aiohttp.ClientTimeout(total=30))
        self.sessions = {}
        self.closed = False
        self.cookie_jar = kwargs.get("cookie_jar") or aiohttp.CookieJar()
        self.options["cookie_jar"] = self.cookie_jar

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        await self.close()

    async def close(self):
        self.closed = True
        for session in self.sessions.values():
            await session.close()
        self.sessions.clear()

    def _session(self, proxy):
        if proxy not in self.sessions:
            if proxy and urlsplit(proxy).scheme.startswith("socks5"):
                from aiohttp_socks import ProxyConnector
                connector = ProxyConnector.from_url(proxy.replace("socks5h://", "socks5://"), rdns=True,
                                                    ssl=trusted_ssl_context())
            else:
                connector = direct_connector()
            self.sessions[proxy] = aiohttp.ClientSession(connector=connector, **self.options)
        return self.sessions[proxy]

    def request(self, method, url, **kwargs):
        return RequestContext(self._request(method, str(url), **kwargs))

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def head(self, url, **kwargs):
        kwargs.setdefault("allow_redirects", False)
        return self.request("HEAD", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    async def _request(self, method, url, **kwargs):
        timeout = kwargs.get("timeout", self.options["timeout"])
        total = timeout.total if isinstance(timeout, aiohttp.ClientTimeout) else timeout
        async with asyncio.timeout(total):
            return await self._request_hops(method, url, **kwargs)

    async def _request_hops(self, method, url, **kwargs):
        from .network_manager import NetworkManager, route

        headers = self.headers.copy()
        headers.update(kwargs.pop("headers", {}) or {})
        headers.popall("Proxy-Authorization", None)
        kwargs["headers"] = headers
        if self.auth is not None:
            kwargs.setdefault("auth", self.auth)
        follow, limit = kwargs.pop("allow_redirects", True), kwargs.pop("max_redirects", 10)
        kwargs.pop("proxy", None)
        history = []
        for index in range(limit + 1):
            selected = await asyncio.to_thread(route, url)
            proxy = NetworkManager.proxy_url() if selected.proxy else ""
            session = self._session(proxy)
            request_proxy = proxy if proxy and not proxy.startswith("socks") else None
            with connection_scope(hostname(url), selected.addresses, direct=not selected.proxy):
                response = await session.request(method, url, proxy=request_proxy, allow_redirects=False, **kwargs)
            if not follow or response.status not in (301, 302, 303, 307, 308) or not response.headers.get("Location"):
                response._history = tuple(history)
                return response
            if index >= limit:
                response.release()
                raise aiohttp.TooManyRedirects(response.request_info, tuple(history))
            target = str(URL(str(response.url)).join(URL(response.headers["Location"])))
            if urlsplit(target).scheme not in {"http", "https"}:
                response.release()
                raise ValueError("Unsupported redirect scheme")
            history.append(response)
            response.release()
            kwargs.pop("params", None)
            if response.status == 303 and method != "HEAD" or response.status in (301, 302) and method == "POST":
                method = "GET"
                kwargs.pop("data", None)
                kwargs.pop("json", None)
                kwargs["headers"] = {k: v for k, v in (kwargs.get("headers") or {}).items() if k.lower() not in {"content-length", "content-type"}}
            if URL(url).origin() != URL(target).origin():
                kwargs.pop("auth", None)
                kwargs.pop("cookies", None)
                kwargs["headers"] = {k: v for k, v in (kwargs.get("headers") or {}).items() if k.lower() not in {"authorization", "cookie"}}
            url = target
        raise RuntimeError("Invalid redirect limit")
