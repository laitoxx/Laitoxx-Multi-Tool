import json
import math
import time
import urllib.parse

from .lua_values import _lua_table_to_python, _python_to_lua
from .net_guard import resolve_destination
from .net_pinning import pinned

_REDIRECTS = {301, 302, 303, 307, 308}
_BLOCKED_HEADERS = {"host", "proxy-authorization", "proxy-connection", "transfer-encoding", "connection"}


class HttpHostMixin:
    def _request_arguments(self, opts):
        limits = self._budget.limits
        headers = opts.get("headers") or {}
        if not isinstance(headers, dict) or len(headers) > limits.http_headers:
            raise ValueError(f"Plugin HTTP headers must be a table with at most {limits.http_headers} entries")
        clean = {}
        for key, value in headers.items():
            key, value = str(key), str(value)
            if key.lower() in _BLOCKED_HEADERS or any(char in key + value for char in "\r\n\0") or len(value) > 8192:
                raise ValueError("Plugin HTTP header is not allowed: " + key)
            clean[key] = value
        arguments = {key: opts[key] for key in ("params", "json", "data") if key in opts}
        body = arguments.get("data")
        payload = json.dumps(arguments["json"], ensure_ascii=False) if "json" in arguments else body
        if isinstance(payload, (str, bytes)) and len(payload) > limits.http_request_body:
            raise ValueError("Plugin HTTP request body exceeds the limit")
        arguments["headers"] = clean
        return arguments

    def _http(self, method, url, options):
        opts = _lua_table_to_python(options) if options is not None else {}
        opts = opts if isinstance(opts, dict) else {}
        method = str(method).upper()
        if method not in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}:
            raise ValueError("Unsupported HTTP method")
        timeout = float(opts.get("timeout", 15))
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Timeout must be a positive finite number")
        timeout = max(.1, min(60, timeout, self._budget.remaining()))
        deadline = time.monotonic() + timeout
        arguments = self._request_arguments(opts)
        url = str(url)
        permissions = self._meta.permissions
        for _hop in range(self._budget.limits.http_redirects + 1):
            self._budget.take_request()
            destination = resolve_destination(url, permissions)
            # I follow redirects myself so every hop passes the destination policy and connects to its own validated addresses.
            with pinned(destination.host, destination.addresses), \
                    self._session.request(method, url, timeout=timeout, stream=True, allow_redirects=False, **arguments) as response:
                location = response.headers.get("Location")
                if response.status_code in _REDIRECTS and location:
                    url = urllib.parse.urljoin(url, location)
                    if response.status_code == 303 or (response.status_code in (301, 302) and method == "POST"):
                        method = "GET"
                        arguments = {key: value for key, value in arguments.items() if key not in ("json", "data")}
                    continue
                body = bytearray()
                for chunk in response.iter_content(65536):
                    if time.monotonic() > deadline:
                        raise TimeoutError("Plugin response deadline exceeded")
                    body.extend(chunk)
                    if len(body) > 2_000_000:
                        raise ValueError("Plugin HTTP response exceeds 2 MB")
                text = body.decode(response.encoding or "utf-8", errors="replace")
                return {"ok": response.status_code < 400, "status": response.status_code, "body": text,
                        "headers": dict(response.headers), "url": response.url or url,
                        "error": "" if response.status_code < 400 else "HTTP " + str(response.status_code)}
        raise ValueError("Plugin HTTP request exceeded the redirect limit")

    def http_request(self, method, url, options=None):
        try:
            result = self._http(method, url, options)
        except Exception as error:
            self._budget.check()
            result = {"ok": False, "status": 0, "body": "", "headers": {}, "url": str(url), "error": str(error)}
        return _python_to_lua(self._lua, result)

    def http_get(self, url, timeout=15, headers_table=None):
        try:
            result = self._http("GET", url, {"timeout": timeout, "headers": _lua_table_to_python(headers_table) or {}})
            return result["body"] if result["ok"] else (None, result["error"])
        except Exception as error:
            self._budget.check()
            return None, str(error)

    def http_post(self, url, data=None, timeout=15, headers_table=None, content_type="application/json"):
        try:
            headers = _lua_table_to_python(headers_table) or {}
            headers.setdefault("Content-Type", str(content_type))
            body = json.dumps(_lua_table_to_python(data), ensure_ascii=False) if hasattr(data, "keys") else data
            result = self._http("POST", url, {"timeout": timeout, "headers": headers, "data": body})
            return result["body"] if result["ok"] else (None, result["error"])
        except Exception as error:
            self._budget.check()
            return None, str(error)
