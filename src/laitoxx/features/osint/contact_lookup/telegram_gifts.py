from urllib.parse import urlencode

from .catalog import TELEGRAM_SOURCE, lookup_url, normalize_query
from .models import LookupCancelled, LookupResult
from .parsing import clean, found, json_value, page_guard
from .transport import FetchError, Transport

_API = "https://api.telegram-gifts.ru"
_GUEST = "gifts.wss"
_MAX_RECIPIENTS = 12


def lookup_telegram_gifts(value, *, cancelled=None, get_page=None):
    query = normalize_query(value, "telegram")
    url = lookup_url(TELEGRAM_SOURCE, query)
    result = LookupResult(TELEGRAM_SOURCE.id, TELEGRAM_SOURCE.name, query, url)
    client = Transport(cancelled, budget=45) if get_page is None else None
    fetch = get_page or client.get
    profile, stats = {"id": query}, {"sent_count": None, "complete": False}
    try:
        page = fetch(url)
        result, blocked = page_guard(TELEGRAM_SOURCE, query, url, page)
        if blocked or page.status != 200:
            return result, profile, stats
        data = _api(fetch, "/web/users/get", query, result)
        record = data.get("response")
        if not isinstance(record, dict) or str(record.get("id")) != query:
            return result, profile, stats
        name = clean(record.get("currentFirstName") or record.get("firstName"))
        username = clean(record.get("currentUsername") or record.get("username"))
        if name:
            profile["title"] = name
        if username:
            profile.update(username="@" + username.lstrip("@"), url="https://t.me/" + username.lstrip("@"))
        response = _api(fetch, "/web/users/sentGifts", query, result, offset=0).get("response")
        if not isinstance(response, list):
            return result, profile, stats
        stats["recipients_seen"] = len(response)
        count, checked, seen = 0, 0, set()
        for recipient in response[:_MAX_RECIPIENTS]:
            if cancelled and cancelled():
                raise LookupCancelled()
            if not isinstance(recipient, dict):
                continue
            index = recipient.get("index")
            if type(index) is not int or index < 0 or index in seen:
                continue
            seen.add(index)
            gifts = _api(fetch, "/web/gifts/get", query, result, index=index).get("response")
            if not isinstance(gifts, list) or not all(_valid_gift(g) for g in gifts):
                continue
            count += len(gifts)
            checked += 1
            stats["sent_count"] = count
        stats["complete"] = len(response) < 25 and checked == len(response)
        if not response:
            stats["sent_count"] = 0
        stats["recipients_checked"] = checked
        return _finish(result, profile, stats)
    except FetchError as error:
        result.reason = str(error)
        return _finish(result, profile, stats)
    except (ValueError, TypeError, KeyError, AttributeError):
        result.reason = "unrecognized_response"
        return _finish(result, profile, stats)
    finally:
        if client:
            client.close()


def _valid_gift(gift):
    return (isinstance(gift, dict) and gift.get("giftId") is not None
            and isinstance(gift.get("date"), (int, float)) and gift["date"] > 0)


def _api(fetch, path, query, result, **params):
    url = _API + path + "?" + urlencode({"id": query, **params, "accessToken": _GUEST})
    page = fetch(url)
    result.evidence.append({"url": url, "http_status": page.status})
    guard, blocked = page_guard(TELEGRAM_SOURCE, query, result.url, page)
    if blocked or page.status != 200:
        raise FetchError(guard.reason if blocked else f"http_{page.status}")
    data = json_value(page.text)
    if not isinstance(data, dict) or data.get("error"):
        raise FetchError("api_unavailable")
    return data


def _finish(result, profile, stats):
    count = stats["sent_count"]
    if count is not None:
        qualifier = "" if stats["complete"] else "не менее "
        evidence = result.evidence[:]
        found(result, [f"Отправлено подарков по данным Telegram Gifts: {qualifier}{count}",
                       "Подсчитаны записи источника; они могут не охватывать всю историю Telegram."])
        result.evidence.extend(evidence)
        if not stats["complete"]:
            result.reason = "partial_count"
        profile["sent_gifts"] = dict(stats)
    return result, profile, stats
