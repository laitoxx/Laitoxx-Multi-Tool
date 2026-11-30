from urllib.parse import quote, urlencode

from .parsing import clean, found, json_value, no_data


def followup_url(source, query, url):
    encoded = quote(query, safe="")
    if source.id.startswith("kontrchk"):
        return "https://kontrchk.ru/proxy_search.php?" + urlencode(
            {"limit": 15, "type": "all", "query": query, "offset": 0})
    if source.id == "apnic":
        return "https://wq.apnic.net/query?searchtext=" + encoded
    if source.parser == "wayback":
        original = url.split("/web/*/", 1)[1]
        return "https://web.archive.org/cdx/search/cdx?" + urlencode(
            {"url": original, "output": "json", "fl": "timestamp,original,statuscode",
             "filter": "statuscode:200", "collapse": "urlkey", "limit": 25})
    if source.parser == "hudson":
        kind = "email" if source.kind == "email" else "username"
        return f"https://cavalier.hudsonrock.com/api/json/v2/osint-tools/search-by-{kind}?{kind}={encoded}"
    if source.id == "leakcheck":
        return "https://leakcheck.io/api/public?check=" + encoded
    if source.id == "gravatar":
        return url + ".json"
    if source.id == "calendar":
        return f"https://calendar.google.com/calendar/ical/{encoded}/public/basic.ics"
    return ""


def parse_public_api(source, result, page):
    if source.id == "calendar":
        from .calendar_parser import parse_calendar

        return parse_calendar(result, page)
    data = json_value(page.text)
    if not isinstance(data, dict):
        return result
    if source.parser == "hudson":
        records = data.get("stealers")
        message = str(data.get("message", "")).lower()
        if not isinstance(records, list):
            return result
        if not records and "not associated with a computer infected" in message:
            return no_data(result)
        if records:

            info = [f"Записей об инфостилерах по данным источника: {len(records)}"]
            for key in ("total_corporate_services", "total_user_services"):
                if isinstance(data.get(key), int):
                    info.append(f"{key}: {data[key]}")
            if source.kind == "phone":
                info.append("Номер искался как username; принадлежность телефонного номера не подтверждена.")
            return found(result, info)
    if source.id == "leakcheck":
        if data.get("success") is False and data.get("error") == "Not found":
            return no_data(result)
        if data.get("success") is True and isinstance(data.get("found"), int):
            count = data["found"]
            if count == 0:
                return no_data(result)
            info = [f"Совпадений в публичном индексе утечек: {count}"]
            for item in data.get("sources", [])[:15]:
                if isinstance(item, dict) and item.get("name"):
                    info.append(f"Источник: {clean(item['name'])}; дата: {clean(item.get('date'))}")
            return found(result, info)
        result.reason = "api_unavailable"
    if source.id == "gravatar":
        return _gravatar(result, data)
    return result


def _gravatar(result, data):
    from .parsing import safe_url

    entries = data.get("entry")
    if not isinstance(entries, list):
        return result
    profiles = []
    for entry in entries[:8]:
        if not isinstance(entry, dict) or not entry.get("displayName"):
            continue
        profiles.append({"name": clean(entry["displayName"]),
                         "url": safe_url(entry.get("profileUrl")) or result.url,
                         "avatar_url": safe_url(entry.get("thumbnailUrl")) if entry.get("thumbnailUrl") else "",
                         "association": "email_hash_profile"})
    return found(result, ["Профиль Gravatar: " + p["name"] for p in profiles], profiles)
