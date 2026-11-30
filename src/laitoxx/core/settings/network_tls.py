import ssl

from requests.adapters import HTTPAdapter

try:
    import truststore
except ImportError:
    truststore = None


class _SystemTrustAdapter(HTTPAdapter):


    def __init__(self, *args, **kwargs):
        self._ssl_context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT) if truststore is not None else None
        super().__init__(*args, **kwargs)

    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        if self._ssl_context is not None:
            pool_kwargs.setdefault("ssl_context", self._ssl_context)
        return super().init_poolmanager(connections, maxsize, block=block, **pool_kwargs)

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        if self._ssl_context is not None:
            proxy_kwargs.setdefault("ssl_context", self._ssl_context)
        return super().proxy_manager_for(proxy, **proxy_kwargs)


def apply_system_trust(session):

    if truststore is not None:
        session.mount("https://", _SystemTrustAdapter())
    return session


