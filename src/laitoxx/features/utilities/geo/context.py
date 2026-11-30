from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from laitoxx.core.settings.network_manager import new_session

from .area import USER_AGENT

_NOMINATIM_LOCK = threading.Lock()
_NEXT_NOMINATIM = 0.0
_WEATHER_GROUPS = (
    ({0}, "clear"),
    ({1, 2, 3}, "cloudy"),
    ({45, 48}, "fog"),
    ({51, 53, 55, 56, 57}, "drizzle"),
    ({61, 63, 65, 66, 67, 80, 81, 82}, "rain"),
    ({71, 73, 75, 77, 85, 86}, "snow"),
    ({95, 96, 99}, "storm"),
)


def weather_kind(code) -> str:
    try:
        code = int(code)
    except (TypeError, ValueError):
        return "unknown"
    for codes, name in _WEATHER_GROUPS:
        if code in codes:
            return name
    return "unknown"


def _get_json(url: str, timeout: float = 10):
    with new_session() as session:
        session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


def reverse_geocode(latitude: float, longitude: float, language: str = "en") -> dict:
    global _NEXT_NOMINATIM
    with _NOMINATIM_LOCK:
        wait = _NEXT_NOMINATIM - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        params = {"lat": f"{latitude:.6f}", "lon": f"{longitude:.6f}", "format": "jsonv2", "zoom": 18,
                  "addressdetails": 1, "accept-language": language}
        try:
            data = _get_json("https://nominatim.openstreetmap.org/reverse?" + urlencode(params))
        finally:
            _NEXT_NOMINATIM = time.monotonic() + 1.1
    address = data.get("address") or {}
    return {
        "display_name": str(data.get("display_name", ""))[:300],
        "country_code": str(address.get("country_code", "")).upper(),
        "country": str(address.get("country", "")),
        "city": str(address.get("city") or address.get("town") or address.get("village") or ""),
        "road": str(address.get("road", "")),
        "house_number": str(address.get("house_number", "")),
        "category": str(data.get("category", "")),
        "type": str(data.get("type", "")),
    }


def current_weather(latitude: float, longitude: float) -> dict:
    params = {"latitude": f"{latitude:.4f}", "longitude": f"{longitude:.4f}", "timezone": "auto",
              "current": "temperature_2m,weather_code,wind_speed_10m,is_day,relative_humidity_2m"}
    data = _get_json("https://api.open-meteo.com/v1/forecast?" + urlencode(params))
    current = data.get("current") or {}
    return {
        "temperature": current.get("temperature_2m"),
        "wind": current.get("wind_speed_10m"),
        "humidity": current.get("relative_humidity_2m"),
        "is_day": bool(current.get("is_day")),
        "kind": weather_kind(current.get("weather_code")),
        "timezone": str(data.get("timezone", "")),
        "utc_offset_seconds": int(data.get("utc_offset_seconds") or 0),
    }


def country_facts(country_code: str, language: str = "en") -> dict:
    facts = {"country": "", "currencies": [], "calling_code": ""}
    code = (country_code or "").upper()
    if len(code) != 2:
        return facts
    try:
        import phonenumbers

        calling = phonenumbers.country_code_for_region(code)
        if calling:
            facts["calling_code"] = f"+{calling}"
    except Exception:
        pass
    try:
        from babel import Locale
        from babel.numbers import get_currency_name, get_currency_symbol, get_territory_currencies

        locale = Locale.parse(language if language in {"ru", "en", "uk", "tr"} else "en")
        facts["country"] = str(locale.territories.get(code, ""))
        facts["currencies"] = [
            {"code": item, "name": get_currency_name(item, locale=locale), "symbol": get_currency_symbol(item, locale=locale)}
            for item in get_territory_currencies(code)[:2]
        ]
    except Exception:
        pass
    return facts


def place_context(latitude: float, longitude: float, *, language: str = "en", country_code: str = "", timezone: str = "") -> dict:
    context: dict = {"latitude": latitude, "longitude": longitude, "issues": []}
    try:
        context["place"] = reverse_geocode(latitude, longitude, language)
    except Exception as error:
        context["place"] = {}
        context["issues"].append(f"Nominatim: {str(error)[:120]}")
    try:
        context["weather"] = current_weather(latitude, longitude)
    except Exception as error:
        context["weather"] = {}
        context["issues"].append(f"Open-Meteo: {str(error)[:120]}")
    code = country_code or context["place"].get("country_code", "")
    context["country_code"] = code.upper()
    context.update(country_facts(code, language))
    if not context.get("country"):
        context["country"] = context["place"].get("country", "")
    zone = context["weather"].get("timezone") or timezone
    context["timezone"] = zone
    offset = context["weather"].get("utc_offset_seconds")
    if offset is not None and "utc_offset_seconds" in context["weather"]:
        context["local_time"] = (datetime.now(UTC) + timedelta(seconds=offset)).strftime("%H:%M")
    return context
