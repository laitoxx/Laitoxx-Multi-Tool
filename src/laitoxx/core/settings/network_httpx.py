import httpx

from .network_context import connection_scope
from .network_policy import hostname


class RoutingTransport(httpx.BaseTransport):
    def __init__(self, **kwargs):
        self.options, self.transports = kwargs, {}

    def handle_request(self, request):
        from .network_manager import NetworkManager, route

        request.headers.pop("Proxy-Authorization", None)
        selected = route(str(request.url))
        proxy = NetworkManager.proxy_url() if selected.proxy else None
        if proxy not in self.transports:
            self.transports[proxy] = httpx.HTTPTransport(proxy=proxy, trust_env=False, **self.options)
        with connection_scope(hostname(str(request.url)), selected.addresses, direct=not selected.proxy):
            return self.transports[proxy].handle_request(request)

    def close(self):
        for transport in self.transports.values():
            transport.close()
        self.transports.clear()


def make_client(**kwargs):
    options = {key: kwargs.pop(key) for key in ("verify", "cert", "http2", "limits") if key in kwargs}
    kwargs.pop("proxy", None)
    kwargs.pop("transport", None)
    kwargs["trust_env"] = False
    kwargs.setdefault("timeout", 30)
    return httpx.Client(transport=RoutingTransport(**options), **kwargs)
