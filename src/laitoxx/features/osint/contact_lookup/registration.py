from __future__ import annotations

import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import quote

import phonenumbers

from .catalog import lookup_url
from .models import LookupResult, Source
from .parsing import json_value
from .public_accounts import github_account, whatsapp_account

_CAPTCHA_MARKERS = ("captcha", "turnstile", "cf-chl", "just a moment", "are you a robot")


@dataclass(frozen=True)
class RegistrationSource(Source):
    # I keep only endpoints that answer whether an address is taken and never send a message to its owner.
    endpoint: str = ""
    payload: Callable[[str], dict] | None = None
    form: bool = False
    judge: Callable[[int, object], str] = lambda _status, _data: ""
    headers: dict = field(default_factory=dict)
    control_domain: str = "gmail.com"
    token_page: str = ""
    lookup: Callable | None = None


def _flag(data, key, yes, no):
    value = data.get(key) if isinstance(data, dict) else None
    return "registered" if value is yes else "not_registered" if value is no else ""


def _spotify(_status, data):
    codes = {1: "not_registered", 20: "registered", 130: "address_rejected"}
    code = data.get("status") if isinstance(data, dict) else None
    return codes.get(code, "") if isinstance(code, int) else ""


def _x(_status, data):
    if isinstance(data, dict) and data.get("taken") is False and data.get("valid") is not True:
        return "address_rejected"
    return _flag(data, "taken", True, False)


def _wordpress(status, data):
    if not isinstance(data, dict):
        return ""
    if status == 404 and data.get("error") == "unknown_user":
        return "not_registered"
    if status == 403 and data.get("error") == "email_login_not_allowed":
        return "registered"
    return "registered" if status == 200 and "passwordless" in data else ""


def _chess(_status, data):
    if isinstance(data, dict) and data.get("reason") == "Invalid Email":
        return "address_rejected"
    if isinstance(data, dict) and data.get("isEmailAvailable") is False and data.get("reason") != "Email In Use":
        return ""
    return _flag(data, "isEmailAvailable", False, True)


def _freelancer(status, data):
    if not isinstance(data, dict):
        return ""
    if status == 200 and data.get("status") == "success":
        return "not_registered"
    code = str(data.get("error_code", ""))
    return "registered" if code.endswith(".EMAIL_TAKEN") else "address_rejected" if code.endswith(".EMAIL_BLOCKED") else ""


def _mewe(status, data):
    if status != 200 or not isinstance(data, dict):
        return ""
    return "registered" if data.get("errorCode") == 109 else "not_registered" if data.get("message") == "ok" else ""


def _mailru(_status, data):
    body = data.get("body") if isinstance(data, dict) and data.get("status") == 200 else None
    return _flag(body, "exists", True, False)


def _pinterest(status, data):
    answer = data.get("resource_response") if isinstance(data, dict) else None
    if status != 200 or not isinstance(answer, dict) or answer.get("status") != "success":
        return ""
    return _flag(answer, "data", True, False)


def _pikabu(_status, data):
    answer = data.get("response", data) if isinstance(data, dict) else None
    if not isinstance(answer, dict):
        return ""
    if answer.get("result") is True:
        return "not_registered"
    return "registered" if answer.get("result") is False and answer.get("message_code") == 4 else ""


def _open_edx(_status, data):
    decisions = data.get("validation_decisions") if isinstance(data, dict) else None
    text = decisions.get("email") if isinstance(decisions, dict) else None
    if not isinstance(text, str):
        return ""
    if not text:
        return "not_registered"
    return "registered" if any(word in text.casefold() for word in ("already", "уже ", "вже ")) else "address_rejected"


def _codecademy(status, data):
    if status == 200 and data == {}:
        return "not_registered"
    errors = data.get("errors") if isinstance(data, dict) else None
    text = str(errors.get("email", "")) if isinstance(errors, dict) else ""
    return "registered" if "already been taken" in text else "address_rejected" if "invalid" in text else ""


def _moonpig(status, data):
    if status == 404 and data == {}:
        return "not_registered"
    return "registered" if status == 200 and isinstance(data, dict) and "password" in data and "state" in data else ""


def _hatena(_status, data):
    if not isinstance(data, dict) or "errors" not in data:
        return ""
    if not data["errors"]:
        return "not_registered"
    return "registered" if "既に使用" in str(data["errors"]) else "address_rejected"


def _uludag(_status, data):
    text = str(data.get("mesaj", "")) if isinstance(data, dict) else ""
    if "error" not in (data if isinstance(data, dict) else {}):
        return "not_registered" if text and data.get("success") == 1 else ""
    return "registered" if "başkasına ait" in text else "address_rejected" if "hatalı" in text else ""


def _aladin(_status, data):
    code = re.search(r"'ResultCode'\s*:\s*'(\d+)'", str(data))
    return {"1": "not_registered", "3": "address_rejected", "4": "registered"}.get(code.group(1), "") if code else ""


def _meneame(status, data):
    text = str(data).strip()
    if status != 200 or len(text) > 200:
        return ""
    if text == "OK":
        return "not_registered"
    return "registered" if "duplicada" in text else "address_rejected" if "no válida" in text else ""


def _rabota(_status, data):
    if isinstance(data, dict) and data.get("valid") is False:
        return "address_rejected"
    return _flag(data, "taken", True, False)


FICTION_AREAS = ("212", "305", "415", "617", "702", "808")


def _rabota_payload(phone):
    try:
        number = phonenumbers.parse(phone)
    except phonenumbers.NumberParseException as error:
        raise ValueError("Unknown country code") from error
    return {"country": phonenumbers.region_code_for_number(number) or "",
            "number": phonenumbers.national_significant_number(number)}


def _source(id_, name, site, endpoint, judge, payload=None, form=False, *, kind="email", **options):
    return RegistrationSource("reg_" + id_, name, kind, site, "registration",
                              endpoint=endpoint, judge=judge, payload=payload, form=form, **options)


REGISTRATION_SOURCES = (
    _source("aladin", "Aladin", "https://www.aladin.co.kr/",
            "https://www.aladin.co.kr/account/wjoin_check.aspx?cmd=check&id=Email&strvalue={encoded}", _aladin),
    _source("anydo", "Any.do", "https://www.any.do/", "https://sm-prod2.any.do/check_email",
            lambda _status, data: _flag(data, "user_exists", True, False), lambda email: {"email": email}),
    _source("chess", "Chess.com", "https://www.chess.com/",
            "https://www.chess.com/callback/email/available?email={encoded}", _chess),
    _source("codecademy", "Codecademy", "https://www.codecademy.com/", "https://www.codecademy.com/register/validate",
            _codecademy, lambda email: {"user": {"email": email}}),
    _source("freelancer", "Freelancer", "https://www.freelancer.com/",
            "https://www.freelancer.com/api/users/0.1/users/check?compact=true", _freelancer,
            lambda email: {"user": {"email": email}}),
    RegistrationSource("reg_github", "GitHub", "email", "https://github.com/", "registration", lookup=github_account),
    _source("hatena", "Hatena", "https://www.hatena.ne.jp/", "https://accounts.hatena.ne.jp/register/validate/email",
            _hatena, lambda email: {"email": email}, True, token_page="https://accounts.hatena.ne.jp/register"),
    _source("mailru", "Mail.ru", "https://mail.ru/", "https://account.mail.ru/api/v1/user/exists?email={encoded}",
            _mailru, scope="mailru", control_domain="mail.ru"),
    _source("meneame", "Menéame", "https://www.meneame.net/",
            "https://www.meneame.net/backend/checkfield?name=email&value={encoded}", _meneame),
    _source("mewe", "MeWe", "https://mewe.com/", "https://mewe.com/api/v2/auth/checkEmail?email={encoded}", _mewe),
    _source("moonpig", "Moonpig", "https://www.moonpig.com/", "https://www.moonpig.com/auth/account-lookup",
            _moonpig, lambda email: {"email": email}),
    _source("mozilla", "Mozilla", "https://accounts.firefox.com/", "https://api.accounts.firefox.com/v1/account/status",
            lambda _status, data: _flag(data, "exists", True, False), lambda email: {"email": email}),
    _source("openedu", "Открытое образование", "https://openedu.ru/",
            "https://courses.openedu.ru/api/user/v1/validation/registration", _open_edx, lambda email: {"email": email}, True),
    _source("pikabu", "Pikabu", "https://pikabu.ru/", "https://pikabu.ru/ajax.php", _pikabu,
            lambda email: {"route": "signup/check-email", "email": email}, True,
            headers={"X-Requested-With": "XMLHttpRequest"}),
    _source("pinterest", "Pinterest", "https://www.pinterest.com/",
            "https://www.pinterest.com/resource/ApiResource/get/?source_url=%2F&data=%7B%22options%22%3A%7B%22url%22%3A"
            "%22%2Fv3%2Fregister%2Fexists%2F%22%2C%22data%22%3A%7B%22email%22%3A%22{encoded}%22%7D%7D%2C%22context%22%3A%7B%7D%7D",
            _pinterest, headers={"X-Requested-With": "XMLHttpRequest", "X-Pinterest-PWS-Handler": "www/password/reset.js"}),
    _source("plurk", "Plurk", "https://www.plurk.com/", "https://www.plurk.com/Users/isEmailFound",
            lambda _status, data: {"True": "registered", "False": "not_registered"}.get(str(data).strip(), ""),
            lambda email: {"email": email}, True),
    _source("posteo", "Posteo", "https://posteo.de/",
            "https://posteo.de/users/new/check_username?user%5Busername%5D={local}",
            lambda _status, data: "not_registered" if data is True else "registered" if data is False else "",
            scope="posteo", control_domain="posteo.de"),
    _source("prometheus", "Prometheus", "https://prometheus.org.ua/",
            "https://courses.prometheus.org.ua/api/user/v1/validation/registration", _open_edx, lambda email: {"email": email}, True),
    _source("rabota", "Rabota.md", "https://www.rabota.md/",
            "https://www.rabota.md/ro/ajax/phone/available-for-registration", _rabota, _rabota_payload, True, kind="phone"),
    _source("spotify", "Spotify", "https://open.spotify.com/",
            "https://spclient.wg.spotify.com/signup/public/v1/account?validate=1&email={encoded}", _spotify),
    _source("uludag", "Uludağ Sözlük", "https://www.uludagsozluk.com/",
            "https://www.uludagsozluk.com/ax/?a=yenit&ne=uyelik&nw=emailKontrol", _uludag, lambda email: {"email": email}, True),
    _source("wordpress", "WordPress.com", "https://wordpress.com/",
            "https://public-api.wordpress.com/rest/v1.1/users/{encoded}/auth-options", _wordpress),
    _source("x", "X (Twitter)", "https://x.com/", "https://api.twitter.com/i/users/email_available.json?email={encoded}", _x),
    RegistrationSource("reg_whatsapp", "WhatsApp", "phone", "https://wa.me/{digits}", "registration", lookup=whatsapp_account),
)


def registration_sources(kind):
    return tuple(source for source in REGISTRATION_SOURCES if source.kind == kind)


def _ask(source, email, client):
    payload = source.payload(email) if source.payload else None
    if source.token_page:
        # I open the registration form first because the check accepts only the token issued with that page.
        page = client.probe(source.token_page)
        token = re.search(r'"csrfToken":"([\w-]+)"', page.text)
        if page.status != 200 or not token:
            return "rate_limited" if page.status == 429 else f"http_{page.status}" if page.status >= 400 else "unrecognized_response", page.status
        payload["csrf"] = token.group(1)
    page = client.probe(source.endpoint.format(encoded=quote(email, safe=""), local=quote(email.partition("@")[0], safe="")),
                        payload, form=source.form, headers=source.headers)
    if page.status == 429:
        return "rate_limited", page.status
    data = json_value(page.text)
    verdict = source.judge(page.status, page.text if data is None else data)
    if verdict:
        return verdict, page.status
    if any(marker in page.text[:200_000].casefold() for marker in _CAPTCHA_MARKERS):
        return "challenge", page.status
    return f"http_{page.status}" if page.status >= 400 else "unrecognized_response", page.status


def check_registration(source, query, client):
    result = LookupResult(source.id, source.name, query, lookup_url(source, query))
    if source.lookup:
        return source.lookup(result, query, client)
    result.evidence.append({"url": source.endpoint.partition("?")[0].replace("/{encoded}", ""), "type": "address_check"})
    result.reason, result.http_status = _ask(source, query, client)
    if result.reason == "registered":
        # I repeat the question for a random contact because a service that calls every contact taken proves nothing.
        # I take the phone from the range reserved for fiction, so it belongs to nobody.
        contact = (f"+1{secrets.choice(FICTION_AREAS)}55501{secrets.randbelow(100):02d}" if source.kind == "phone"
                   else f"lx{secrets.token_hex(9)}@{source.control_domain}")
        control, _status = _ask(source, contact, client)
        if control == "registered":
            result.reason = "ambiguous"
        elif control != "not_registered":
            result.reason = "unrecognized_response" if control == "address_rejected" else control
    result.status = {"registered": "found", "not_registered": "no_data"}.get(result.reason, "unchecked")
    return result
