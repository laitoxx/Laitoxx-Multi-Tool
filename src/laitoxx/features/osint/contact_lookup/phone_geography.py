import math


def _record(rows, country, scope=""):
    matches = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("address"), dict):
            continue
        if str(row["address"].get("country_code", "")).lower() != country.lower():
            continue
        kind = row.get("addresstype") or row.get("type")
        if scope and kind != scope:
            continue
        if kind not in {"country", "state", "province", "region", "county", "city", "town", "village", "municipality"}:
            continue
        try:
            lat, lon = float(row["lat"]), float(row["lon"])
        except (KeyError, ValueError, TypeError):
            continue
        if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
            matches.append(row)
    if not matches:
        return None
    first = matches[0]
    # I reject competing places instead of attaching an arbitrary city to the number.
    if any(abs(float(row["lat"]) - float(first["lat"])) > .05 or
           abs(float(row["lon"]) - float(first["lon"])) > .05 for row in matches[1:]):
        return None
    return first


def _ring_valid(ring):
    if not isinstance(ring, list) or not 4 <= len(ring) <= 15000 or ring[0] != ring[-1]:
        return False
    for point in ring:
        if not isinstance(point, list) or len(point) < 2:
            return False
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in point[:2]):
            return False
        if not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90:
            return False
    return True


def _geometry_valid(geometry):
    if not isinstance(geometry, dict) or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        return False
    coordinates = geometry.get("coordinates")
    polygons = [coordinates] if geometry["type"] == "Polygon" else coordinates
    if not isinstance(polygons, list) or not polygons or len(polygons) > 15000:
        return False
    count = 0
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon or len(polygon) > 15000:
            return False
        for ring in polygon:
            if not _ring_valid(ring):
                return False
            count += len(ring)
            if count > 15000:
                return False
    return True


def _layer(row, role):
    geometry = row.get("geojson")
    if not _geometry_valid(geometry):
        geometry = {"type": "Point", "coordinates": [float(row["lon"]), float(row["lat"])]}
    return {"role": role, "name": str(row.get("name") or str(row.get("display_name", "")).split(",")[0])[:160],
            "geometry": geometry, "latitude": float(row["lat"]), "longitude": float(row["lon"]),
            "source": "https://www.openstreetmap.org/" + str(row.get("osm_type", "relation")) + "/" + str(row.get("osm_id", ""))}


def locate_area(profile, client):
    code, language = profile["country_code"], profile["language"]
    hint = profile.get("area_en") or profile["country_en"]
    scope = "" if profile.get("area_en") else "country"
    row = _record(client.search(hint, code, language, scope), code, scope)
    if row is None:
        profile["issues"].append({"source": "OpenStreetMap", "reason": "area_not_resolved"})
        return
    address = row["address"]
    kind = row.get("addresstype") or row.get("type")
    role = "city" if kind in {"city", "town", "village", "municipality"} else "country" if kind == "country" else "region"
    layer = _layer(row, role)
    profile["layers"].append(layer)
    if role == "country":
        return
    profile["weather_point"] = [layer["latitude"], layer["longitude"]]
    profile["weather_scope"] = role
    region = address.get("state") or address.get("province") or address.get("region")
    profile["region"] = region or (layer["name"] if role == "region" else "")
    if role == "city":
        profile["city"] = layer["name"]
        if region and region != layer["name"]:
            region_row = _record(client.search(region, code, language, "state"), code, "state")
            if region_row:
                profile["layers"].insert(0, _layer(region_row, "region"))
