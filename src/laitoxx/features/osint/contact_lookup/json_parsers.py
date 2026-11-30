from urllib.parse import quote

from .parsing import clean, found, json_value, no_data, query_present, safe_url, soup_for


def parse_json(source, result, page, document=None):
    data = json_value(page.text)
    if source.id == "github_email" and data is None:
        if document is not None:
            data = json_value(document.github_payload)
        else:
            script = soup_for(page.text).select_one('script[data-target="react-app.embeddedData"]')
            data = json_value(script.get_text()) if script else None
    if source.id == "duolingo":
        return duolingo(result, data)
    if source.id == "github_email":
        return github(result, data)
    if source.id.startswith("kontrchk"):
        return kontrchk(result, data)
    if source.id == "apnic":
        return apnic(result, data)
    if source.parser == "wayback":
        return wayback(result, data)
    return result


def duolingo(result, data):
    users = data.get("users") if isinstance(data, dict) else None
    if not isinstance(users, list):
        return result
    if not users:
        return no_data(result)
    profiles = []
    for user in users[:8]:
        if not isinstance(user, dict) or not user.get("username"):
            continue
        if user.get("email") and user["email"].casefold() != result.query.casefold():
            continue
        username = clean(user["username"])
        picture = user.get("picture", "")
        if picture.startswith("//"):
            picture = "https:" + picture
        profiles.append({"name": clean(user.get("name") or username), "username": username,
                         "url": "https://www.duolingo.com/profile/" + quote(username, safe=""),
                         "avatar_url": safe_url(picture) if picture else "",
                         "association": "email_search_result"})
    return found(result, ["Профиль Duolingo: " + p["username"] for p in profiles], profiles)


def github(result, data):
    if not isinstance(data, dict):
        return result
    payload = data.get("payload", {}).get("blackbirdSearchRoute", {})
    if not isinstance(payload, dict) or payload.get("type") != "commits" or payload.get("errors"):
        return result
    items, count = payload.get("results"), payload.get("result_count")
    if not isinstance(items, list) or not isinstance(count, int):
        return result
    if not items and count == 0:
        return no_data(result)
    if items and count > 0:
        info = [f"Коммитов с email автора/коммитера: {count}", "Email в git-коммите задаёт автор; это не доказательство владения аккаунтом."]
        for item in items[:15]:
            if isinstance(item, dict):
                title = item.get("message") or item.get("hl_subject") or item.get("sha")
                if title:
                    info.append(clean(soup_for(str(title)).get_text(" ")))
        return found(result, info)
    return result


def kontrchk(result, data):
    if not isinstance(data, dict) or data.get("error"):
        return result
    records = data.get("data", {}).get("counterparties") if isinstance(data.get("data"), dict) else None
    if not isinstance(records, list) or not isinstance(data.get("total"), int):
        return result
    if data["total"] == 0 and not records:
        return no_data(result)
    fields = ("name", "short_name", "full_name", "inn", "ogrn", "address", "region", "status")
    info = ["; ".join(f"{key}: {clean(obj[key])}" for key in fields if obj.get(key))
            for obj in records[:20] if isinstance(obj, dict)]
    return found(result, info)


def apnic(result, data):
    if not isinstance(data, list):
        return result
    info, comments = [], []
    for obj in data[:100]:
        if not isinstance(obj, dict):
            continue
        if obj.get("type") == "comments":
            comments.extend(str(v) for v in obj.get("comments", [])[:20])
        if obj.get("type") != "object":
            continue
        attrs = obj.get("attributes", [])
        text = "; ".join(f"{clean(a.get('name'))}: {clean(' '.join(map(str, a.get('values', []))))}"
                         for a in attrs[:30] if isinstance(a, dict))
        if query_present(text, result.query):
            info.append(text)
    if info:
        return found(result, info)
    if any("no entries found" in c.casefold() for c in comments):
        return no_data(result)
    return result


def wayback(result, data):
    if not isinstance(data, list):
        return result
    if not data:
        return no_data(result)
    if not isinstance(data[0], list) or data[0] != ["timestamp", "original", "statuscode"]:
        return result
    if len(data) == 1:
        return no_data(result)
    info = ["Архивные страницы по имени почтового ящика; принадлежность текущему email не подтверждена."]
    for row in data[1:26]:
        if isinstance(row, list) and len(row) == 3 and str(row[2]) == "200":
            url = safe_url(row[1])
            if url:
                info.append(f"{row[0]}: https://web.archive.org/web/{quote(str(row[0]), safe='')}/{url}")
    return found(result, info) if len(info) > 1 else result
