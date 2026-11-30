from __future__ import annotations

from laitoxx.features.osint.contact_lookup.models import LookupCancelled
from laitoxx.features.osint.contact_lookup.phone_geo_client import PhoneGeoClient
from laitoxx.features.osint.contact_lookup.transport import FetchError


def _specificity(address: str) -> int:
    parts = [part for part in address.split(",") if part.strip()]
    return len(parts) + sum(char.isdigit() for char in address[-12:]) * 2


def _candidates(address: str) -> list[str]:
    parts = [part.strip() for part in address.replace("/", ", ").split(",") if part.strip()]
    options = [address]
    if len(parts) > 2:
        options.append(", ".join(parts[1:]))
    if len(parts) > 3:
        options.append(", ".join(parts[-3:]))
    return list(dict.fromkeys(options))


def rank_addresses(addresses: list[tuple[str, int]], limit: int) -> list[tuple[str, int]]:
    ranked = sorted(addresses, key=lambda item: (-_specificity(item[0]), -item[1]))
    return ranked[:limit]


def geocode_addresses(
    addresses: list[tuple[str, int]],
    *,
    country_code: str = "",
    language: str = "ru",
    cancelled=None,
    limit: int = 8,
    on_layer=None,
) -> list[dict]:
    layers: list[dict] = []
    seen: dict[tuple[float, float], dict] = {}
    client = PhoneGeoClient(cancelled)
    try:
        for address, count in rank_addresses(addresses, limit):
            if cancelled and cancelled():
                break
            rows = []
            try:
                for candidate in _candidates(address):
                    rows = client.search(candidate, country_code or "", language)
                    if rows:
                        break
                if not rows and country_code:
                    rows = client.search(address, "", language)
            except LookupCancelled:
                break
            except (FetchError, ValueError, TypeError):
                continue
            row = next((item for item in rows if item.get("lat") and item.get("lon")), None)
            if row is None:
                continue
            latitude, longitude = round(float(row["lat"]), 5), round(float(row["lon"]), 5)
            if (latitude, longitude) in seen:
                existing = seen[(latitude, longitude)]
                existing["count"] += count
                if on_layer is not None:
                    on_layer(existing)
                continue
            try:
                rank = int(row.get("place_rank") or 0)
            except (TypeError, ValueError):
                rank = 0
            precision = "exact" if rank >= 28 else "street" if rank >= 22 else "area"
            layer = {
                "role": "leak",
                "name": address[:80],
                "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
                "latitude": latitude,
                "longitude": longitude,
                "precision": precision,
                "count": count,
                "resolved": str(row.get("display_name", ""))[:200],
                "source": "https://www.openstreetmap.org/" + str(row.get("osm_type", "node")) + "/" + str(row.get("osm_id", "")),
            }
            seen[(latitude, longitude)] = layer
            layers.append(layer)
            if on_layer is not None:
                on_layer(layer)
    finally:
        client.close()
    return layers
