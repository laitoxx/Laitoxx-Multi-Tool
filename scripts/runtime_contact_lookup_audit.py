from __future__ import annotations

import json
import threading
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from laitoxx.features.osint.contact_lookup import service
from laitoxx.features.osint.contact_lookup.catalog import EMAIL_SOURCES, PHONE_SOURCES, lookup_url, normalize_query
from laitoxx.features.osint.contact_lookup.followups import parse_public_api
from laitoxx.features.osint.contact_lookup.models import LookupCancelled, LookupResult, Page
from laitoxx.features.osint.contact_lookup.parsers import parse_page
from laitoxx.features.osint.contact_lookup.telegram_gifts import lookup_telegram_gifts
from laitoxx.features.osint.contact_lookup.transport import FetchError, Transport, check_public_url

SOURCES = {s.id: s for s in (*PHONE_SOURCES, *EMAIL_SOURCES)}
PHONE = "+79990000000"
EMAIL = "analyst@example.org"


def parse(name, text, status=200, query=None):
    source = SOURCES[name]
    query = query or (PHONE if source.kind == "phone" else EMAIL)
    url = lookup_url(source, query)
    return parse_page(source, query, url, Page(url, status, text))


def urls_and_statuses():
    assert len(PHONE_SOURCES) == 26 and len(EMAIL_SOURCES) == 23
    assert normalize_query("8 (999) 000-00-00", "phone") == PHONE
    assert normalize_query("9990000000", "phone") == PHONE
    assert normalize_query("+1 (212) 555-0123", "phone") == "+12125550123"
    for value in ("++79990000000", "799+90000000", "123", "abc", "٧٩٩٩٠٠٠٠٠٠٠"):
        try:
            normalize_query(value, "phone")
        except ValueError:
            pass
        else:
            raise AssertionError(value)
    assert "phone=9990000000" in lookup_url(SOURCES["antiagent"], PHONE)
    assert "phone=89990000000" in lookup_url(SOURCES["gigasim"], PHONE)
    assert "keywordSearch=%2B79990000000" in lookup_url(SOURCES["b2b"], PHONE)
    assert lookup_url(SOURCES["antiagent"], "+12125550123") == ""
    assert lookup_url(SOURCES["mailru"], EMAIL) == ""
    assert lookup_url(SOURCES["mailru_blogs"], "analyst@bk.ru") == ""
    for source in SOURCES.values():
        query = PHONE if source.kind == "phone" else EMAIL
        assert "9127252558" not in lookup_url(source, query)
        for status in (403, 429, 503):
            result = parse(source.id, '<h1>Found</h1>', status)
            assert result.status == "unchecked" and result.reason == f"http_{status}"
        assert parse(source.id, "<title>Just a moment...</title>").reason == "challenge"
        assert parse(source.id, f"<h1>{query}</h1><p>Search public records</p>").status == "unchecked"
    assert parse("mysmsbox", "<h1>Защита от DDoS</h1>").reason == "challenge"
    print("PASS 49 provider routes, normalization, challenges and query-echo rejection")


def html_contracts():
    empty = f"<h1>{PHONE}</h1>Нет ни одного отзыва об этом номере."
    unrelated = '<aside class="newReviews"><div class="review">Another number, scam</div></aside>'
    assert parse("callfilter", empty + unrelated).status == "no_data"
    assert parse("m2bomber", '<table class="phones-table"><thead><tr><td>Телефон</td></tr></thead><tbody></tbody></table>').status == "no_data"
    assert parse("sravni", f"<h1>{PHONE}</h1><main><ul><li>Регион телефона: не определен</li><li>Оператор связи: не определен</li></ul></main>").status == "no_data"
    zvonkoff = f'<h1>{PHONE}</h1><div class="sectionInfo__statsItemTitle">Россия, тестовый регион</div><div class="sectionInfo__statsItemTitle">Рейтинг \u2013 н/a</div>'
    result = parse("zvonkoff", zvonkoff + unrelated)
    assert result.status == "found" and result.information == ["Россия, тестовый регион"]
    streamed = f'''<h1>{PHONE}</h1><div hidden id="S:1"><main><dl><dt>Оператор</dt><dd>Test carrier</dd></dl></main></div><script>$RC("B:1","S:1")</script>'''
    assert parse("ktozvonil", streamed).status == "found"
    shell = f'<h1>{PHONE}</h1><div id="no-results" style="display:none"><p style="display:none">Ничего не найдено</p></div>'
    assert parse("kontrchk_phone", shell).status == "unchecked"
    assert parse("netrubi", f'<h1>{PHONE}</h1><div class="phone-comments">Добавьте первый отзыв</div>').status == "unchecked"
    assert parse("netrubi", f'<h1>{PHONE}</h1><div class="phone-comments"><div class="comment-text">Звонили с предложением рекламы.</div></div>').status == "found"
    assert parse("spamcalls", "User reports for the phone number are not (no longer) available.", 410).status == "no_data"
    assert parse("gravatar", "<h1>Page not found</h1>", 404).status == "no_data"
    assert parse("ruzvonok", "<h1>Page Not Found</h1>", 404).status == "unchecked"
    assert parse("whoxy", f"<title>{EMAIL} owns 0 domain names!</title>").status == "no_data"
    assert parse("okvedo_phone", f"<h1>{PHONE}</h1><p>0 записей по условиям</p>").status == "no_data"
    assert parse("cleantalk", f'<h1 class="search__title">{EMAIL} is Fake</h1>').status == "found"
    for name in ("bigbase", "mapmyfitness"):
        assert parse(name, "ИНФОРМАЦИЯ НАЙДЕНА").status == "unchecked"
    schema = {"@graph": [{"@type": "Person", "name": "Test profile", "email": EMAIL,
                          "url": "https://profiles.example.org/analyst", "image": "/portrait.png"}]}
    result = parse("eecolog", '<script type="application/ld+json">' + json.dumps(schema) + '</script>')
    assert result.status == "found" and result.profiles[0]["avatar_url"] == "https://e-ecolog.ru/portrait.png"
    schema["@graph"][0]["email"] = "other@example.org"
    assert parse("eecolog", '<script type="application/ld+json">' + json.dumps(schema) + '</script>').status == "unchecked"
    assert parse("eecolog", f'<h1>{EMAIL}</h1><meta property="og:image" content="https://example.org/logo.png">').profiles == []
    print("PASS actual HTML patterns, hidden empty templates, React streaming and portrait attribution")


def json_contracts():
    assert parse("duolingo", '{"users":[]}').status == "no_data"
    assert parse("duolingo", '{"error":"rate limited"}').status == "unchecked"
    data = {"users": [{"username": "public_analyst", "name": "Demo Analyst", "picture": "//images.example.org/a.png"}]}
    result = parse("duolingo", json.dumps(data))
    assert result.status == "found" and result.profiles[0]["avatar_url"].startswith("https://")
    payload = {"payload": {"blackbirdSearchRoute": {"results": [], "type": "commits", "result_count": 0, "errors": []}}}
    script = '<script data-target="react-app.embeddedData" type="application/json">' + json.dumps(payload) + '</script>'
    assert parse("github_email", script).status == "no_data"
    assert parse("kontrchk_email", '{"data":{"counterparties":[]},"total":0}').status == "no_data"
    assert parse("kontrchk_email", '{"total":0}').status == "unchecked"
    assert parse("kontrchk_email", '{"data":{"counterparties":[{"name":"Demo LLC","inn":"0000000000"}]},"total":1}').status == "found"
    assert parse("apnic", '[{"type":"comments","comments":["%ERROR:101: no entries found"]}]').status == "no_data"
    objects = [{"type": "object", "attributes": [{"name": "e-mail", "values": [EMAIL]}, {"name": "person", "values": ["Demo Analyst"]}]}]
    assert parse("apnic", json.dumps(objects)).status == "found"
    assert parse("mailru_photo", '[]', query="analyst@mail.ru").status == "no_data"
    for name, data in (("hudson_email", {"stealers": [], "message": "This email address is not associated with a computer infected by an info-stealer."}),
                       ("leakcheck", {"success": False, "error": "Not found"})):
        result = parse_public_api(SOURCES[name], parse(name, ""), Page("https://example.org", 200, json.dumps(data)))
        assert result.status == "no_data"
    result = parse_public_api(SOURCES["hudson_email"], parse("hudson_email", ""), Page("https://example.org", 200, json.dumps({"stealers": [{"password": "NEVER_EXPORT"}], "total_user_services": 1})))
    assert result.status == "found" and "NEVER_EXPORT" not in str(result.to_dict())
    print("PASS typed public API results, empty/error distinction and aggregate-only exposure")


class FakeClient:
    def __init__(self, _cancelled=None):
        self.calls = []
        self.closed = False

    def get(self, url):
        self.calls.append(url)
        if "proxy_search.php" in url:
            text = '{"data":{"counterparties":[]},"total":0}'
        else:
            text = f'<h1>{PHONE}</h1><div id="no-results" style="display:none">Ничего не найдено</div>'
        return Page(url, 200, text)

    def close(self):
        self.closed = True


def execution():
    fake = FakeClient()
    result = service.lookup_source(SOURCES["kontrchk_phone"], PHONE, transport_factory=lambda _: fake)
    assert result.status == "no_data" and len(fake.calls) == 2 and fake.closed
    assert result.final_url.startswith("https://kontrchk.ru/proxy_search.php?")
    cancel = threading.Event()
    active, maximum = 0, 0
    lock = threading.Lock()

    def fetch(source, query, cancelled):
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(active, maximum)
        time.sleep(0.02)
        with lock:
            active -= 1
        return LookupResult(source.id, source.name, query, lookup_url(source, query))

    with patch.object(service, "lookup_source", fetch):
        report = service.lookup_contacts(PHONE, "phone", cancelled=cancel.is_set, on_result=lambda _: cancel.set())
    assert maximum <= 4 and report["cancelled"] and len(report["results"]) <= 4 and active == 0
    print("PASS verified followup, session cleanup, four-worker bound and cancellation")


def telegram_counts():
    def fetch(url):
        if "telegram-gifts.ru/people/" in url:
            return Page(url, 200, '<div id="root"></div>')
        if "/users/get?" in url:
            data = {"response": {"id": "123456", "firstName": "Demo"}}
        elif "/sentGifts?" in url:
            data = {"response": [{"index": 0, "id": "receiver1"}, {"index": 1, "id": "receiver2"}]}
        else:
            index = int(parse_qs(urlsplit(url).query)["index"][0])
            data = {"response": [{"giftId": str(i), "date": 1700000000, "stars": 10} for i in range(index + 1)]}
        return Page(url, 200, json.dumps(data))

    result, profile, stats = lookup_telegram_gifts("123456", get_page=fetch)
    assert result.status == "found" and stats["sent_count"] == 3 and stats["complete"]
    assert profile["sent_gifts"]["sent_count"] == 3

    def partial(url):
        if "/gifts/get" in url and "index=1" in url:
            raise FetchError("timeout")
        return fetch(url)

    result, _, stats = lookup_telegram_gifts("123456", get_page=partial)
    assert result.reason == "partial_count" and stats["sent_count"] == 1 and not stats["complete"]

    def empty(url):
        if "/sentGifts?" in url:
            return Page(url, 200, '{"response":[]}')
        return fetch(url)

    _, _, stats = lookup_telegram_gifts("123456", get_page=empty)
    assert stats["sent_count"] == 0 and stats["complete"]
    result, _, stats = lookup_telegram_gifts("123456", get_page=lambda url: Page(url, 403, "Forbidden"))
    assert result.status == "unchecked" and stats["sent_count"] is None
    from laitoxx.features.osint.tongue.telegram_discovery import discover_telegram, discovery_report

    class Web:
        def get_text(self, url):
            page = fetch(url)
            return page.text, page.url, page.status

    discovery = discover_telegram("123456", web=Web())
    assert discovery_report(discovery)["summary"]["telegram_sent_gifts"] == 3
    print("PASS Telegram sent gifts vs recipients, verified zero, partial/error counts and TONgue integration")


class Response:
    def __init__(self, data=b"<h1>ok</h1>", status=200, headers=None):
        self.status_code = status
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}
        self.url = "https://example.org/source"
        self.data = data
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def iter_content(self, _size):
        yield self.data


def network_bounds():
    for url in ("file:///etc/passwd", "http://127.0.0.1/a", "http://localhost/a", "https://user:password@example.org", "http://192.168.0.1", "http://example.org:22"):
        try:
            check_public_url(url)
        except FetchError:
            pass
        else:
            raise AssertionError(url)
    client = Transport()
    response = Response(b"x" * 100)
    try:
        with patch.object(client.session, "get", return_value=response):
            try:
                client.download("https://example.org", limit=10)
            except FetchError as error:
                assert str(error) == "response_too_large"
            else:
                raise AssertionError("unbounded response")
        assert response.closed
        denied = Response(b"huge challenge page", status=403, headers={"Content-Length": "3000000"})
        with patch.object(client.session, "get", return_value=denied):
            status, _, data, _ = client.download("https://example.org", limit=10)
            assert status == 403 and data == b"" and denied.closed
        client.cancelled = lambda: True
        try:
            client.get("https://example.org")
        except LookupCancelled:
            pass
        else:
            raise AssertionError("cancellation ignored")
    finally:
        client.close()
    print("PASS HTTP download limits, URL protocols and cancellation")


def main():
    urls_and_statuses()
    html_contracts()
    json_contracts()
    execution()
    telegram_counts()
    network_bounds()
    print("contact lookup runtime audit passed")


if __name__ == "__main__":
    main()
