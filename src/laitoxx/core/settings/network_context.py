from contextlib import contextmanager
from contextvars import ContextVar

SCOPE = ContextVar("network_scope", default="application")
FORCE_PROXY = ContextVar("network_force_proxy", default=False)
CONNECTION = ContextVar("network_connection", default=None)


@contextmanager
def network_scope(scope):
    token = SCOPE.set(scope)
    try:
        yield
    finally:
        SCOPE.reset(token)


@contextmanager
def connection_scope(host, addresses=(), direct=False):
    token = CONNECTION.set({"host": host if direct else "", "addresses": set(addresses) if direct else set(),
                            "pinned": tuple(addresses) if direct else ()})
    try:
        yield
    finally:
        CONNECTION.reset(token)
