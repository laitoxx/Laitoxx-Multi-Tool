from __future__ import annotations

import re
from urllib.parse import quote

from .parsing import found, json_value, soup_for

_GITHUB = "https://api.github.com"
_WHATSAPP_TITLE = "Share on WhatsApp"


def _github_json(client, path):
    page = client.probe(_GITHUB + path, headers={"Accept": "application/vnd.github+json"})
    data = json_value(page.text)
    if page.status == 429 or (page.status == 403 and "rate limit" in page.text.casefold()):
        return None, "rate_limited", page.status
    if page.status != 200 or not isinstance(data, dict):
        return None, f"http_{page.status}" if page.status >= 400 else "unrecognized_response", page.status
    return data, "", page.status


def _items(data):
    items = data.get("items")
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else None


def _same(value, email):
    return isinstance(value, str) and value.casefold() == email.casefold()


def github_account(result, email, client):
    result.evidence.append({"url": _GITHUB + "/search/users", "type": "public_api_request"})
    term = quote(email, safe="")
    data, result.reason, result.http_status = _github_json(client, f"/search/users?per_page=5&q={term}+in:email")
    users = _items(data) if data else None
    if users is None:
        result.reason = result.reason or "unrecognized_response"
        return result
    logins, confirmed = {}, False
    for user in users[:5]:
        # I read every candidate because the search also returns accounts with a similar address.
        login = quote(str(user.get("login") or ""), safe="")
        account, reason, _status = _github_json(client, f"/users/{login}") if login else (None, "", None)
        if reason == "rate_limited":
            result.reason = reason
            break
        if account and _same(account.get("email"), email):
            # I mark organizations because GitHub lets them publish an address without confirming it.
            person = account.get("type") == "User"
            confirmed = confirmed or person
            logins[login] = "Адрес указан в профиле GitHub" if person else "Адрес вписала организация, GitHub его не подтверждал"
    if not confirmed and result.reason != "rate_limited":
        data, reason, _status = _github_json(client, f"/search/commits?per_page=5&q=author-email:{term}")
        commits = _items(data) if data else None
        if commits is None and not logins:
            result.reason = reason or "unrecognized_response"
            return result
        for item in commits or []:
            commit, author = item.get("commit"), item.get("author")
            signed = commit.get("author") if isinstance(commit, dict) else None
            if isinstance(author, dict) and author.get("login") and isinstance(signed, dict) and _same(signed.get("email"), email):
                logins[quote(str(author["login"]), safe="")] = "GitHub связал коммиты с этим адресом с аккаунтом"
    if logins:
        status = result.http_status
        profiles = [{"name": login, "url": f"https://github.com/{login}", "association": "email_search_result"} for login in logins]
        result = found(result, [f"{login}: {why}" for login, why in logins.items()], profiles)
        result.http_status = status
    elif result.reason != "rate_limited":
        result.status, result.reason = "no_data", "no_public_profile"
    return result


def whatsapp_account(result, phone, client):
    digits = re.sub(r"\D", "", phone)
    page = client.probe(f"https://api.whatsapp.com/send/?phone={digits}&type=phone_number", headers={"Accept-Language": "en-US"})
    result.http_status = page.status
    if page.status != 200:
        result.reason = "rate_limited" if page.status == 429 else f"http_{page.status}" if page.status >= 400 else "unrecognized_response"
        return result
    soup = soup_for(page.text)
    meta = {name: str((soup.select_one(f'meta[property="og:{name}"]') or {}).get("content") or "").strip()
            for name in ("title", "image", "description")}
    if not meta["title"] or not meta["image"]:
        return result
    photo = meta["image"].startswith("https://pps.whatsapp.net/")
    if meta["title"] == _WHATSAPP_TITLE and not photo:
        result.status, result.reason = "no_data", "no_public_profile"
        return result
    name = "" if meta["title"] == _WHATSAPP_TITLE else meta["title"]
    info = [name, meta["description"] if name else "", "Фото профиля открыто всем" if photo else ""]
    return found(result, info, [{"name": name or "WhatsApp", "url": f"https://wa.me/{digits}"}])
