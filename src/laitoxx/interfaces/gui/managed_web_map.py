import itertools
import os
import threading
import weakref
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from PyQt6 import sip
from PyQt6.QtCore import QBuffer, QIODevice, QUrl, pyqtSignal
from PyQt6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)

from laitoxx.core.settings.network_manager import new_session


def register_map_schemes():
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--disable-background-networking" not in flags:
        flags += " --disable-background-networking --dns-prefetch-disable"
    if "--proxy-server=http://127.0.0.1:9" not in flags:
        # I keep Chromium's native network stack on a closed local endpoint; map resources use the manager.
        flags += " --proxy-server=http://127.0.0.1:9 --proxy-bypass-list=<-loopback>"
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = flags.strip()
    for name, port in ((b"ltxhttps", 443), (b"ltxhttp", 80)):
        if QWebEngineUrlScheme.schemeByName(name).name():
            continue
        scheme = QWebEngineUrlScheme(name)
        scheme.setSyntax(QWebEngineUrlScheme.Syntax.HostAndPort)
        scheme.setDefaultPort(port)
        scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme | QWebEngineUrlScheme.Flag.CorsEnabled)
        QWebEngineUrlScheme.registerScheme(scheme)


class MapInterceptor(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        scheme = info.requestUrl().scheme()
        if scheme in {"http", "https"}:
            target = QUrl(info.requestUrl())
            target.setScheme("ltx" + scheme)
            info.redirect(target)
        elif scheme not in {"ltxhttp", "ltxhttps", "data", "about", "blob"}:
            info.block(True)


class ResourceCache:
    def __init__(self, limit_bytes: int = 48_000_000):
        self.limit = limit_bytes
        self.size = 0
        self.items: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
        self.lock = threading.Lock()

    def get(self, url):
        with self.lock:
            item = self.items.get(url)
            if item is not None:
                self.items.move_to_end(url)
            return item

    def put(self, url, data, mime):
        if not mime or len(data) > self.limit // 8:
            return
        with self.lock:
            previous = self.items.pop(url, None)
            if previous is not None:
                self.size -= len(previous[0])
            self.items[url] = (data, mime)
            self.size += len(data)
            while self.size > self.limit and self.items:
                _, (old, _) = self.items.popitem(last=False)
                self.size -= len(old)


_CACHE = ResourceCache()
_SHARED = {}


def _fetch(client, url):
    cached = _CACHE.get(url)
    if cached is not None:
        return cached
    with client.get(url, timeout=(5, 10), stream=True) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > 4_000_000:
                raise ValueError("Map resource exceeds 4 MB")
        result = bytes(data), response.headers.get("Content-Type", "application/octet-stream").split(";", 1)[0]
        _CACHE.put(url, *result)
        return result


def _publish(owner, identifier, future):
    handler = owner()
    if handler is None:
        return
    try:
        data, mime = future.result()
    except Exception:
        data, mime = b"", ""
    try:
        handler.completed.emit(identifier, data, mime)
    except RuntimeError:
        pass


class MapResourceHandler(QWebEngineUrlSchemeHandler):
    completed = pyqtSignal(int, bytes, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.jobs = {}
        self.identifiers = itertools.count()
        self.client = new_session()
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="map-resource")
        self.completed.connect(self._finish)
        pool, client = self.pool, self.client
        self.destroyed.connect(lambda: pool.shutdown(wait=False, cancel_futures=True))
        self.destroyed.connect(client.close)

    def requestStarted(self, job):
        if job.requestMethod() != b"GET" or len(self.jobs) >= 96:
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return
        target = QUrl(job.requestUrl())
        target.setScheme(target.scheme().removeprefix("ltx"))
        identifier = next(self.identifiers)
        self.jobs[identifier] = job
        job.destroyed.connect(lambda: self.jobs.pop(identifier, None))
        url = target.toString(QUrl.ComponentFormattingOption.FullyEncoded)
        cached = _CACHE.get(url)
        if cached is not None:
            self._finish(identifier, *cached)
            return
        future = self.pool.submit(_fetch, self.client, url)
        owner = weakref.ref(self)
        future.add_done_callback(lambda task: _publish(owner, identifier, task))

    def _finish(self, identifier, data, mime):
        job = self.jobs.pop(identifier, None)
        if job is None or sip.isdeleted(job):
            return
        if not mime:
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
            return
        buffer = QBuffer(job)
        buffer.setData(data)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        job._response_buffer = buffer
        job.reply(mime.encode("ascii", errors="replace"), buffer)


def shared_map_profile():
    profile = _SHARED.get("profile")
    if profile is not None and not sip.isdeleted(profile):
        return profile
    register_map_schemes()
    profile = QWebEngineProfile()
    interceptor = MapInterceptor(profile)
    handler = MapResourceHandler(profile)
    profile.setUrlRequestInterceptor(interceptor)
    for scheme in (b"ltxhttp", b"ltxhttps"):
        profile.installUrlSchemeHandler(scheme, handler)
    _SHARED.update(profile=profile, interceptor=interceptor, handler=handler)
    return profile


def configure_map_view(view):
    profile = shared_map_profile()
    page = QWebEnginePage(profile, view)
    view.setPage(page)
    view._managed_profile = profile


PREWARM_RESOURCES = (
    "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
    "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
)


def _prefetch(urls):
    with new_session() as client:
        for url in urls:
            try:
                _fetch(client, url)
            except Exception:
                return


def prewarm_web_engine():
    if _SHARED.get("prewarm") is not None:
        return
    # I only prefetch map scripts into the shared cache: starting a hidden Chromium view blocked the interface thread.
    urls = [QUrl(url).toString(QUrl.ComponentFormattingOption.FullyEncoded) for url in PREWARM_RESOURCES]
    _SHARED["prewarm"] = threading.Thread(target=_prefetch, args=(urls,), name="map-prefetch", daemon=True)
    _SHARED["prewarm"].start()
