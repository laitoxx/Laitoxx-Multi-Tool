from __future__ import annotations

import hashlib
import re
from urllib.parse import quote

from .models import Source

PHONE_SOURCES = (
    Source("antiagent", "Antiagent (Кемерово)", "phone", "https://kem.antiagent.ru/phone.html?phone={national}", scope="ru"),
    Source("b2b", "B2B.house", "phone", "https://b2b.house/companies/?keywordSearch={encoded}", scope="ru"),
    Source("callfilter", "Callfilter", "phone", "https://callfilter.app/{digits}"),
    Source("firmlist", "Firmlist", "phone", "https://firmlist.ru/phone/{digits}.html", scope="ru"),
    Source("gigasim", "Gigasim", "phone", "https://gigasim.ru/useful-service/phone-info?phone={domestic}", scope="ru"),
    Source("hudson_phone", "Hudson Rock", "phone", "https://www.hudsonrock.com/search/username/{encoded}", "hudson"),
    Source("ktozvonil", "КтоЗвонил.ru", "phone", "https://ktozvonil.ru/{digits}", scope="ru"),
    Source("m2bomber", "M2bomber", "phone", "https://ru.m2bomber.com/catalogue/phones/byprefix/{national}", scope="ru"),
    Source("malwarebytes", "Malwarebytes Scam Check", "phone", "https://www.malwarebytes.com/scam-check/phone#/results?phone={encoded}", "spa"),
    Source("mysmsbox", "MySMSBox", "phone", "https://mysmsbox.ru/phone-search/{digits}", scope="ru"),
    Source("netrubi", "НеТруби", "phone", "https://netrubi.ru/nomer/{national}", scope="ru"),
    Source("ruzvonok", "RuZvonok", "phone", "https://ruzvonok.com/phone/{digits}", scope="ru"),
    Source("spamcalls", "SpamCalls", "phone", "https://spamcalls.net/en/num/{digits}"),
    Source("spravkainform", "СправкаИнформ", "phone", "https://spravkainform.ru/search?term={encoded}&city=", scope="ru"),
    Source("spravportal", "СправПортал", "phone", "https://www.spravportal.ru/services/who-calls/num/{digits}", scope="ru"),
    Source("sravni", "Сравни", "phone", "https://svyaz.sravni.ru/kto-zvonil/{digits}/", scope="ru"),
    Source("kto_zvonil_mne", "Кто звонил мне", "phone", "https://kto-zvonil-mne.ru/phone/{national}", scope="ru"),
    Source("zvonili", "Звонили.com", "phone", "https://zvonili.com/phone/{national}", scope="ru"),
    Source("zvonkoff", "Звонкофф", "phone", "https://zvonkoff.net/ru/number/{digits}", scope="ru"),
    Source("kontrchk_phone", "КонтрЧек", "phone", "https://kontrchk.ru/search?query={encoded}", "directory", "ru"),
    Source("okvedo_phone", "ОКВЭДО", "phone", "https://okvedo.ru/search?q={encoded}", "directory", "ru"),
    Source("kaspersky", "Kaspersky Who Calls", "phone", "https://whocalls.kaspersky.ru/info/{digits}", scope="ru"),
    Source("ktozvonil_net", "WhoCalled.net", "phone", "https://ktozvonil.net/en/number/{digits}"),
    Source("movizor", "Мовизор", "phone", "https://movizor-info.ru/phones/search/?q={encoded}", "directory", "ru"),
    Source("spravkaru", "SpravkaRU", "phone", "http://en.spravkaru.net/peoples/7/{prefix}/{subscriber}/", "directory", "ru"),
    Source("bigbase", "Bigbase", "phone", "https://bigbase.cc", "landing"),
)

EMAIL_SOURCES = (
    Source("apnic", "APNIC Whois", "email", "https://wq.apnic.net/static/search.html?query={encoded}", "apnic"),
    Source("duolingo", "Duolingo", "email", "https://www.duolingo.com/2017-06-30/users?email={encoded}", "duolingo"),
    Source("eecolog", "Е-Эколог", "email", "https://e-ecolog.ru/email/{encoded}", "directory"),
    Source("github_email", "GitHub commits", "email", "https://github.com/search?q=committer-email:{encoded}+author-email:{encoded}&type=commits", "github"),
    Source("calendar", "Google public calendar", "email", "https://calendar.google.com/calendar/u/0/embed?src={encoded}", "calendar"),
    Source("gravatar", "Gravatar", "email", "https://gravatar.com/{sha256}", "gravatar"),
    Source("hudson_email", "Hudson Rock", "email", "https://www.hudsonrock.com/search/email/{encoded}", "hudson"),
    Source("leakcheck", "LeakCheck", "email", "https://leakcheck.io/?check={encoded}", "spa"),
    Source("mailru_blogs", "Wayback: Mail.ru blogs", "email", "https://web.archive.org/web/*/http://www.blogs.mail.ru/mail/{local}/*", "wayback", "mailru"),
    Source("mailru_photo", "Wayback: Mail.ru photos", "email", "https://web.archive.org/web/*/http://www.photo.mail.ru/mail/{local}/*", "wayback", "mailru"),
    Source("mailru", "Мой Мир", "email", "https://my.mail.ru/{domain}/{local}", "profile", "mailru"),
    Source("scamsearch", "ScamSearch", "email", "https://scamsearch.io/search_report?searchoption=all&search={encoded}", "directory"),
    Source("viewdns", "ViewDNS reverse Whois", "email", "https://viewdns.info/reversewhois/?q={encoded}", "directory"),
    Source("whoisology", "Whoisology", "email", "https://whoisology.com/email/{encoded}/1", "directory"),
    Source("whoxy", "Whoxy", "email", "https://www.whoxy.com/search.php?email={encoded}", "directory"),
    Source("kontrchk_email", "КонтрЧек", "email", "https://kontrchk.ru/search?query={encoded}", "directory"),
    Source("mapmyfitness", "MapMyFitness", "email", "https://www.mapmyfitness.com/", "landing"),
    Source("okvedo_email", "ОКВЭДО", "email", "https://okvedo.ru/search?q={encoded}", "directory"),
    Source("cleantalk", "CleanTalk", "email", "https://cleantalk.org/email-checker/{encoded}", "directory"),
    Source("mailru_otvet", "Wayback: Mail.ru answers", "email", "https://web.archive.org/web/*/http://otvet.mail.ru/mail/{local}/*", "wayback", "mailru"),
    Source("mailru_video", "Wayback: Mail.ru video", "email", "https://web.archive.org/web/*/http://www.video.mail.ru/mail/{local}/*", "wayback", "mailru"),
    Source("myspace", "Myspace", "email", "https://myspace.com/search/people?q={encoded}", "profile"),
    Source("seldon", "Seldon Basis", "email", "https://basis.myseldon.com/ru/search?search={encoded}&view=tile", "directory"),
)
TELEGRAM_SOURCE = Source("telegram_gifts", "Telegram Gifts", "telegram", "https://telegram-gifts.ru/people/{digits}", "telegram_gifts")


def normalize_query(value: str, kind: str) -> str:
    value = value.strip()
    if kind == "email":
        from ..email_osint import normalize_email
        return normalize_email(value)
    if kind == "telegram":
        if re.fullmatch(r"[1-9][0-9]{0,19}", value):
            return value
        raise ValueError("Enter a positive numeric Telegram ID")
    if kind != "phone" or not re.fullmatch(r"\+?[0-9\s().-]+", value):
        raise ValueError("Enter a phone number in international format")
    digits = re.sub(r"\D", "", value)
    if len(digits) == 10 and not value.startswith("+"):
        digits = "7" + digits
    elif len(digits) == 11 and digits.startswith("8") and not value.startswith("+"):
        digits = "7" + digits[1:]
    if not re.fullmatch(r"[1-9][0-9]{6,14}", digits):
        raise ValueError("Enter a phone number containing 7-15 digits")
    return "+" + digits


def lookup_url(source, query):
    digits = re.sub(r"\D", "", query) if source.kind != "email" else ""
    national = digits[1:] if digits.startswith("7") and len(digits) == 11 else digits
    local, _, domain = query.rpartition("@")
    if source.scope == "ru" and not (digits.startswith("7") and len(digits) == 11):
        return ""
    if source.scope == "mailru" and domain not in {"mail.ru", "bk.ru", "list.ru", "inbox.ru"}:
        return ""

    if source.parser == "wayback" and domain != "mail.ru":
        return ""
    return source.template.format(encoded=quote(query, safe=""), digits=digits, national=national,
                                  domestic="8" + national, prefix=national[:3], subscriber=national[3:],
                                  local=quote(local, safe=""), domain=quote(domain, safe=""),
                                  sha256=hashlib.sha256(query.strip().lower().encode()).hexdigest())
