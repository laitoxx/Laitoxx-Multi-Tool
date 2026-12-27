from __future__ import annotations

import json

import pytest

from laitoxx.features.osint.contact_lookup import service
from laitoxx.features.osint.contact_lookup.models import Page
from laitoxx.features.osint.contact_lookup.registration import (
    REGISTRATION_SOURCES,
    check_registration,
    registration_sources,
)
from laitoxx.features.osint.contact_lookup.transport import FetchError, Transport

EMAIL = "owner@example.org"
SOURCES = {source.id.removeprefix("reg_"): source for source in REGISTRATION_SOURCES if not source.lookup}
FORM = "https://accounts.hatena.ne.jp/register"
TAKEN = {
    "aladin": (200, "{'ResultMsg':'used','ResultCode':'4','Id':'Email'}"),
    "codecademy": (400, {"errors": {"email": "has already been taken"}}),
    "hatena": (200, {"errors": ["入力されたメールアドレスは既に使用されています。"]}),
    "meneame": (200, "Dirección de correo duplicada, o fue usada recientemente"),
    "moonpig": (200, {"password": True, "state": "active"}),
    "posteo": (200, "false"),
    "uludag": (200, {"error": 1, "mesaj": "girdiğiniz e-mail adresi başkasına ait."}),
    "anydo": (200, {"user_exists": True}),
    "chess": (226, {"isEmailAvailable": False, "reason": "Email In Use"}),
    "freelancer": (409, {"status": "error", "error_code": "UserExceptionCodes.EMAIL_TAKEN"}),
    "mailru": (200, {"status": 200, "body": {"exists": True}}),
    "mewe": (200, {"message": "Email already taken", "errorCode": 109}),
    "mozilla": (200, {"exists": True}),
    "openedu": (200, {"validation_decisions": {"email": "Похоже, адрес уже привязан к существующей учётной записи."}}),
    "pikabu": (200, {"result": False, "message": "busy", "message_code": 4, "data": []}),
    "pinterest": (200, {"resource_response": {"status": "success", "code": 0, "data": True}}),
    "plurk": (200, "True"),
    "prometheus": (200, {"validation_decisions": {"email": "This email is already associated with an existing account"}}),
    "rabota": (200, {"valid": True, "taken": True, "htmlMessage": "used"}),
    "spotify": (200, {"status": 20}),
    "wordpress": (403, {"error": "email_login_not_allowed"}),
    "x": (200, {"valid": False, "taken": True}),
}
FREE = {
    "aladin": (200, "{'ResultMsg':'free','ResultCode':'1','Id':'Email'}"),
    "codecademy": (200, {}),
    "hatena": (200, {"errors": None}),
    "meneame": (200, "OK"),
    "moonpig": (404, {}),
    "posteo": (200, "true"),
    "uludag": (200, {"success": 1, "mesaj": "OK."}),
    "anydo": (200, {"user_exists": False}),
    "chess": (200, {"isEmailAvailable": True, "reason": "Email Available"}),
    "freelancer": (200, {"status": "success"}),
    "mailru": (200, {"status": 200, "body": {"exists": False}}),
    "mewe": (200, {"message": "ok"}),
    "mozilla": (200, {"exists": False}),
    "openedu": (200, {"validation_decisions": {"email": ""}}),
    "pikabu": (200, {"result": True, "message": "", "message_code": 0, "data": []}),
    "pinterest": (200, {"resource_response": {"status": "success", "code": 0, "data": False}}),
    "plurk": (200, "False"),
    "prometheus": (200, {"validation_decisions": {"email": ""}}),
    "rabota": (200, {"valid": True, "taken": False, "htmlMessage": None}),
    "spotify": (200, {"status": 1}),
    "wordpress": (404, {"error": "unknown_user"}),
    "x": (200, {"valid": True, "taken": False}),
}


def contact(name):
    return EMAIL if SOURCES[name].kind == "email" else "+37369123456"


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def probe(self, url, payload=None, *, form=False, headers=None):
        if url == FORM:
            return Page(url, 200, '{"csrfToken":"abc123"}')
        self.calls.append((url, payload))
        status, body = self.answers.pop(0)
        return Page(url, status, body if isinstance(body, str) else json.dumps(body))

    def close(self):
        pass


def test_every_service_has_recorded_answers():
    assert set(SOURCES) == set(TAKEN) == set(FREE)


@pytest.mark.parametrize("name", list(SOURCES))
def test_registered_address_is_confirmed_by_a_random_one(name):
    client = FakeClient(TAKEN[name], FREE[name])
    result = check_registration(SOURCES[name], contact(name), client)
    assert (result.status, result.reason) == ("found", "registered")
    first, second = client.calls
    assert first != second and "owner" not in str(second) and "69123456" not in str(second)
    assert "owner" not in result.url + str(result.evidence)


@pytest.mark.parametrize("name", list(SOURCES))
def test_free_address_needs_one_request(name):
    client = FakeClient(FREE[name])
    result = check_registration(SOURCES[name], contact(name), client)
    assert (result.status, result.reason) == ("no_data", "not_registered")
    assert len(client.calls) == 1


@pytest.mark.parametrize("name", list(SOURCES))
def test_service_that_calls_every_address_taken_proves_nothing(name):
    result = check_registration(SOURCES[name], contact(name), FakeClient(TAKEN[name], TAKEN[name]))
    assert (result.status, result.reason) == ("unchecked", "ambiguous")


def test_failed_control_request_leaves_the_address_unchecked():
    for control, reason in (((429, ""), "rate_limited"), ((503, ""), "http_503"), ((200, {"status": 130}), "unrecognized_response")):
        result = check_registration(SOURCES["spotify"], EMAIL, FakeClient(TAKEN["spotify"], control))
        assert (result.status, result.reason) == ("unchecked", reason)


@pytest.mark.parametrize("name", list(SOURCES))
@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ((429, ""), "rate_limited"),
        ((403, "<html>Complete the CAPTCHA</html>"), "challenge"),
        ((200, "<html>Just a moment...</html>"), "challenge"),
        ((503, "down"), "http_503"),
        ((200, "[]"), "unrecognized_response"),
        ((200, '{"message": "new format"}'), "unrecognized_response"),
    ],
)
def test_unclear_answer_is_never_a_verdict(name, answer, reason):
    client = FakeClient(answer)
    result = check_registration(SOURCES[name], contact(name), client)
    assert (result.status, result.reason) == ("unchecked", reason)
    assert len(client.calls) == 1


def test_rejected_address_is_not_a_free_one():
    for name, answer in (
        ("spotify", (200, {"status": 130})),
        ("chess", (417, {"isEmailAvailable": False, "reason": "Invalid Email"})),
        ("freelancer", (400, {"error_code": "UserExceptionCodes.EMAIL_BLOCKED"})),
        ("x", (200, {"valid": False, "taken": False})),
        ("prometheus", (200, {"validation_decisions": {"email": "A properly formatted e-mail is needed"}})),
        ("aladin", (200, "{'ResultMsg':'bad','ResultCode':'3','Id':'Email'}")),
        ("codecademy", (400, {"errors": {"email": "is invalid"}})),
        ("hatena", (200, {"errors": ["入力されたメールアドレスに誤りがあります。"]})),
        ("meneame", (200, "Dirección de correo no válida")),
        ("uludag", (200, {"error": 1, "mesaj": "girdiğiniz e-mail adresi hatalı."})),
        ("rabota", (200, {"valid": False, "taken": False})),
    ):
        result = check_registration(SOURCES[name], contact(name), FakeClient(answer))
        assert (result.status, result.reason) == ("unchecked", "address_rejected")


def test_registrations_are_checked_only_on_request(monkeypatch):
    asked = []

    def fake(source, query, cancelled=None):
        asked.append(source.id)
        return service.LookupResult(source.id, source.name, query, "")

    monkeypatch.setattr(service, "lookup_source", fake)
    service.lookup_contacts(EMAIL, "email", source_ids=set())
    service.lookup_contacts("+79990000000", "phone", source_ids=set())
    assert asked == []
    service.lookup_contacts("+79990000000", "phone", source_ids=set(), registration=True)
    assert sorted(asked) == ["reg_rabota", "reg_whatsapp"]
    asked.clear()
    service.lookup_contacts(EMAIL, "email", source_ids=set(), registration=True)
    assert sorted(asked) == sorted(source.id for source in registration_sources("email"))


def test_probe_uses_the_shared_url_policy():
    client = Transport()
    with pytest.raises(FetchError):
        client.probe("http://127.0.0.1/")
    client.close()


def test_mailru_is_asked_only_about_its_own_domains():
    client = FakeClient(TAKEN["mailru"], FREE["mailru"])
    assert check_registration(SOURCES["mailru"], "owner@mail.ru", client).reason == "registered"
    assert client.calls[1][0].endswith("%40mail.ru")

    def no_network(_cancelled):
        raise AssertionError("request for a foreign domain")

    result = service.lookup_source(SOURCES["mailru"], EMAIL, transport_factory=no_network)
    assert (result.status, result.reason) == ("unchecked", "not_applicable")


def account(id_, query, *answers):
    source = next(item for item in REGISTRATION_SOURCES if item.id == id_)
    client = FakeClient(*answers)
    return check_registration(source, query, client), client


def test_github_links_only_a_profile_with_the_same_address():
    result, _client = account(
        "reg_github", EMAIL,
        (200, {"items": [{"login": "similar"}, {"login": "owner"}]}),
        (200, {"login": "similar", "email": "co-owner@example.org"}),
        (200, {"login": "owner", "email": "Owner@example.org", "type": "User"}),
    )
    assert result.status == "found"
    assert [profile["url"] for profile in result.profiles] == ["https://github.com/owner"]


def test_github_uses_the_account_linked_to_commits():
    commit = {"commit": {"author": {"email": EMAIL}}, "author": {"login": "dev"}}
    foreign = {"commit": {"author": {"email": "x@example.org"}}, "author": {"login": "other"}}
    unlinked = {"commit": {"author": {"email": EMAIL}}, "author": None}
    result, _client = account("reg_github", EMAIL, (200, {"items": []}), (200, {"items": [commit, foreign, unlinked]}))
    assert [profile["name"] for profile in result.profiles] == ["dev"]


def test_github_marks_an_organization_and_still_looks_for_the_person():
    commit = {"commit": {"author": {"email": EMAIL}}, "author": {"login": "dev"}}
    result, _client = account(
        "reg_github", EMAIL,
        (200, {"items": [{"login": "org"}]}),
        (200, {"login": "org", "email": EMAIL, "type": "Organization"}),
        (200, {"items": [commit]}),
    )
    assert [profile["name"] for profile in result.profiles] == ["org", "dev"]
    assert "не подтверждал" in result.information[0]


def test_github_without_a_match_does_not_deny_the_account():
    result, _client = account("reg_github", EMAIL, (200, {"items": []}), (200, {"items": []}))
    assert (result.status, result.reason) == ("no_data", "no_public_profile")


def test_github_limit_and_errors_stay_unchecked():
    limit = (403, {"message": "API rate limit exceeded"})
    for answers, reason in (
        ((limit,), "rate_limited"),
        (((200, {"items": [{"login": "a"}]}), limit), "rate_limited"),
        (((200, {"items": []}), limit), "rate_limited"),
        (((503, "down"),), "http_503"),
        (((200, "[]"),), "unrecognized_response"),
    ):
        result, client = account("reg_github", EMAIL, *answers)
        assert (result.status, result.reason) == ("unchecked", reason)
        assert not client.answers


def whatsapp_page(title, image, description="text"):
    return f'''<meta property="og:title" content="{title}"/><meta property="og:image" content="{image}"/>
    <meta property="og:description" content="{description}"/>'''


def test_whatsapp_shows_a_public_name_and_never_denies_an_account():
    default = "https://static.whatsapp.net/rsrc.php/logo.png"
    result, client = account("reg_whatsapp", "+41798931892", (200, whatsapp_page("World Health Organization", "https://pps.whatsapp.net/v/1.jpg")))
    assert result.status == "found" and result.information[0] == "World Health Organization"
    assert result.profiles[0]["url"] == "https://wa.me/41798931892"
    assert "phone=41798931892&" in client.calls[0][0]
    result, _client = account("reg_whatsapp", "+12025550123", (200, whatsapp_page("Share on WhatsApp", default)))
    assert (result.status, result.reason) == ("no_data", "no_public_profile")
    for answer, reason in (((429, ""), "rate_limited"), ((200, "<html></html>"), "unrecognized_response")):
        result, _client = account("reg_whatsapp", "+12025550123", answer)
        assert (result.status, result.reason) == ("unchecked", reason)


def test_phone_with_an_unknown_country_stays_unchecked():
    result = service.lookup_source(SOURCES["rabota"], "+9999999999", transport_factory=lambda _cancelled: FakeClient())
    assert (result.status, result.reason) == ("unchecked", "unrecognized_response")


def test_rabota_gets_a_country_and_a_fictional_control_number():
    client = FakeClient(TAKEN["rabota"], FREE["rabota"])
    check_registration(SOURCES["rabota"], "+37369123456", client)
    assert client.calls[0][1] == {"country": "MD", "number": "69123456"}
    assert client.calls[1][1]["country"] == "US" and client.calls[1][1]["number"][3:8] == "55501"


def test_hatena_sends_the_token_of_the_form():
    client = FakeClient(FREE["hatena"])
    check_registration(SOURCES["hatena"], EMAIL, client)
    assert client.calls[0][1] == {"email": EMAIL, "csrf": "abc123"}


@pytest.mark.parametrize(("status", "text", "reason"), [
    (200, "<html></html>", "unrecognized_response"), (403, "", "http_403"), (429, "", "rate_limited")])
def test_hatena_without_a_token_stays_unchecked(status, text, reason):
    class NoToken(FakeClient):
        def probe(self, url, payload=None, **options):
            assert url == FORM
            return Page(url, status, text)

    result = check_registration(SOURCES["hatena"], EMAIL, NoToken())
    assert (result.status, result.reason) == ("unchecked", reason)


def test_posteo_is_asked_only_about_its_own_addresses():
    result = service.lookup_source(SOURCES["posteo"], EMAIL, transport_factory=lambda _cancelled: FakeClient())
    assert result.reason == "not_applicable"
    client = FakeClient(TAKEN["posteo"], FREE["posteo"])
    service.lookup_source(SOURCES["posteo"], "owner@posteo.de", transport_factory=lambda _cancelled: client)
    assert client.calls[0][0].endswith("=owner")
