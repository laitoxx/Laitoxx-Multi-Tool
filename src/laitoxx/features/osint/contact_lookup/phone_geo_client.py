import copy
import json
import math
import threading
import time
from collections import OrderedDict
from urllib.parse import urlencode

from .models import LookupCancelled
from .transport import FetchError, Transport

_LOCK = threading.Lock()
_CACHE = OrderedDict()
_NEXT_REQUEST = 0.0


class PhoneGeoClient:
    def __init__(self, cancelled=None):
        self.cancelled = cancelled or (lambda: False)
        self.transport = Transport(self.cancelled, budget=28)
        self.transport.session.headers["User-Agent"] = "Laitoxx-Multi-Tool/3.0 (https://github.com/laitoxx/Laitoxx-Multi-Tool; phone area map)"

    def close(self):
        self.transport.close()

    def _json(self, url):
        page = self.transport.get(url)
        if page.status != 200:
            raise FetchError(f"http_{page.status}")
        try:
            return json.loads(page.text)
        except ValueError as error:
            raise FetchError("unrecognized_response") from error

    def search(self, name, country, language="en", featuretype=""):
        global _NEXT_REQUEST
        params = {"q": name, "countrycodes": country.lower(), "format": "jsonv2", "limit": 3,
                  "addressdetails": 1, "polygon_geojson": 1, "polygon_threshold": 0.01,
                  "accept-language": language}
        if featuretype:
            params["featuretype"] = featuretype
        key = tuple(params.items())
        # I serialize cache misses to respect Nominatim's one-request-per-second limit.
        while not _LOCK.acquire(timeout=0.1):
            self.transport.check()
        try:
            self.transport.check()
            cached = _CACHE.get(key)
            if cached and time.monotonic() - cached[0] < 86400:
                _CACHE.move_to_end(key)
                return copy.deepcopy(cached[1])
            while time.monotonic() < _NEXT_REQUEST:
                self.transport.check()
                time.sleep(max(0, min(0.1, _NEXT_REQUEST - time.monotonic())))
            try:
                data = self._json("https://nominatim.openstreetmap.org/search?" + urlencode(params))
            finally:
                _NEXT_REQUEST = time.monotonic() + 1.05
            if not isinstance(data, list):
                raise FetchError("unrecognized_response")
            _CACHE[key] = time.monotonic(), data
            _CACHE.move_to_end(key)
            while len(_CACHE) > 32:
                _CACHE.popitem(last=False)
            return copy.deepcopy(data)
        finally:
            _LOCK.release()

    def weather(self, latitude, longitude):
        params = {"latitude": latitude, "longitude": longitude,
                  "current": "temperature_2m,weather_code,wind_speed_10m", "timezone": "auto"}
        data = self._json("https://api.open-meteo.com/v1/forecast?" + urlencode(params))
        if not isinstance(data, dict) or not isinstance(data.get("current"), dict):
            raise FetchError("unrecognized_response")
        current = data["current"]
        for field in ("temperature_2m", "wind_speed_10m", "weather_code"):
            value = current.get(field)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise FetchError("unrecognized_response")
        if data.get("timezone") is not None and not isinstance(data["timezone"], str):
            raise FetchError("unrecognized_response")
        return {"temperature": current.get("temperature_2m"), "code": current.get("weather_code"),
                "wind": current.get("wind_speed_10m"), "time": current.get("time"),
                "timezone": data.get("timezone"), "source": "https://open-meteo.com/"}


def enrich_phone(profile, cancelled=None, client_factory=PhoneGeoClient):
    from .phone_geography import locate_area

    result = copy.deepcopy(profile)
    if not profile.get("valid") or not profile.get("country_code"):
        return result
    client = client_factory(cancelled)
    try:
        locate_area(result, client)
        point = result.get("weather_point")
        if point and not (cancelled and cancelled()):
            try:
                result["weather"] = client.weather(*point)
            except (FetchError, ValueError, TypeError) as error:
                result["issues"].append({"source": "Open-Meteo", "reason": str(error)})
    except LookupCancelled:
        raise
    except (FetchError, ValueError, TypeError, KeyError) as error:
        result["issues"].append({"source": "OpenStreetMap", "reason": str(error)})
    finally:
        client.close()
    return result
