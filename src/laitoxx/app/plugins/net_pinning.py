from __future__ import annotations

import contextlib
import contextvars

from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError
from urllib3.util import connection

from laitoxx.core.settings.network_tls import PrivateTLSContextMixin, _SystemTrustAdapter

_UNSET = object()
_PINNED: contextvars.ContextVar = contextvars.ContextVar("laitoxx_plugin_pinned_destination", default=_UNSET)


def _canonical(host: str) -> str:
    host = host.strip("[]").rstrip(".").lower()
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


@contextlib.contextmanager
def pinned(host: str, addresses: tuple[str, ...] | None):
    token = _PINNED.set((_canonical(host), addresses))
    try:
        yield
    finally:
        _PINNED.reset(token)


class _PinnedConnectionMixin:
    def _new_conn(self):
        pin = _PINNED.get()
        if pin is _UNSET:
            raise NewConnectionError(self, "Plugin connection has no validated destination")
        host, addresses = pin
        if addresses is None:
            return super()._new_conn()
        if _canonical(self.host) != host:
            raise NewConnectionError(self, f"Plugin connection to {self.host} does not match the validated destination")
        options = {}
        if self.source_address:
            options["source_address"] = self.source_address
        if self.socket_options:
            options["socket_options"] = self.socket_options
        error = NewConnectionError(self, "Plugin destination has no validated address")
        # I connect to the addresses the policy approved so a second DNS answer can never pick the target.
        # I leave self.host untouched, so the Host header, TLS SNI and certificate checks keep the original name.
        for address in addresses:
            try:
                return connection.create_connection((address, self.port), self.timeout, **options)
            except TimeoutError:
                error = ConnectTimeoutError(
                    self, f"Connection to {self.host} timed out. (connect timeout={self.timeout})"
                )
            except OSError as failure:
                error = NewConnectionError(self, f"Failed to establish a new connection: {failure}")
        raise error


class _PinnedHTTPConnection(_PinnedConnectionMixin, HTTPConnection):
    pass


class _PinnedHTTPSConnection(_PinnedConnectionMixin, HTTPSConnection):
    pass


class _PinnedHTTPPool(HTTPConnectionPool):
    ConnectionCls = _PinnedHTTPConnection


class _PinnedHTTPSPool(PrivateTLSContextMixin, HTTPSConnectionPool):
    ConnectionCls = _PinnedHTTPSConnection


class PinnedAdapter(_SystemTrustAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        # I swap only the direct pools; proxied requests use proxy_manager_for and keep their own routing.
        self.poolmanager.pool_classes_by_scheme = {"http": _PinnedHTTPPool, "https": _PinnedHTTPSPool}


def pin_session(session):
    adapter = PinnedAdapter()
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session
