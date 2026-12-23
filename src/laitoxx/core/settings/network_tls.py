import ssl

from requests.adapters import HTTPAdapter

try:
    import truststore
except ImportError:
    truststore = None


class PrivateTLSContextMixin:
    # I give every connection its own context: truststore sets CERT_NONE during a handshake,
    # I must not let parallel handshakes on a shared context read that state and skip verification.
    def _new_conn(self):
        conn = super()._new_conn()
        # I leave unverified requests to urllib3: a truststore context checks the host name and refuses CERT_NONE.
        if truststore is not None and self.cert_reqs not in ("CERT_NONE", ssl.CERT_NONE):
            conn.ssl_context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        return conn


def _use_private_contexts(manager):
    # I derive from the class already in use so direct, HTTP proxy and SOCKS managers keep their own connections.
    pools = manager.pool_classes_by_scheme
    secure = pools["https"]
    if not issubclass(secure, PrivateTLSContextMixin):
        secure = type(secure.__name__, (PrivateTLSContextMixin, secure), {})
        manager.pool_classes_by_scheme = {**pools, "https": secure}
    return manager


class _SystemTrustAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        _use_private_contexts(self.poolmanager)

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        return _use_private_contexts(super().proxy_manager_for(proxy, **proxy_kwargs))


def apply_system_trust(session):

    if truststore is not None:
        session.mount("https://", _SystemTrustAdapter())
    return session
