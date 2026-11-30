from __future__ import annotations

import re
from datetime import UTC, datetime

_SYMBOLS = re.compile(
    r"[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200b-\u200f\u2028-\u202f\u2060-\u206f\ufeff]"
)
_DROP_EXACT = {
    "password", "pass", "pwd", "passwd", "hash", "salt", "cvv", "cvv2", "cvc", "cvc2", "pin", "pincode",
    "secret", "token", "accesstoken", "apikey", "cardexpiration", "expirydate", "expiry", "expdate",
    "securitycode", "secretquestion", "secretanswer", "answer",
}
_DROP_PREFIXES = ("password", "passwd", "hash", "salt", "creditcardhash", "cardhash", "token", "secret")
_CREDENTIAL_PREFIXES = ("password", "passwd", "pass", "pwd", "hash", "salt")
_CARD_KEYS = {"creditcard", "cardnumber", "card", "pan", "bankcard", "debitcard", "ccnumber"}
_ID_KEYS = {
    "passport", "passportnumber", "passportseries", "docnumber", "documentnumber", "snils", "inn", "ssn",
    "medicalpolicy", "accountnumber", "bonuscardnumber", "driverlicense", "license", "taxid", "nationalid",
    "idnumber", "iban", "bankaccount", "document",
}

CATEGORIES = {
    "person": ("user", {
        "fullname", "firstname", "lastname", "middlename", "fathername", "name", "surname", "patronymic",
        "contactperson", "leadername", "gender", "sex", "age", "citizenship", "nationality", "relationship",
        "religion", "lang",
    }),
    "phone": ("phone", {"phone", "mobilephone", "workphone", "homephone", "tel", "telephone", "msisdn"}),
    "email": ("mail", {"email", "emails", "mail"}),
    "address": ("ip-pin", {
        "address", "pointaddress", "deliveryaddress", "street", "house", "apartment", "floor", "room",
        "district", "city", "region", "state", "country", "postcode", "zip", "zipcode", "location",
        "birthplace", "building",
    }),
    "date": ("calendar", {
        "bday", "birthday", "dob", "birthdate", "date", "regdate", "lastactive", "lastlogin", "issuedat",
        "created", "updated",
    }),
    "social": ("user-scan", {
        "vkid", "telegramid", "nickname", "login", "username", "skype", "link", "url", "avatar", "site",
        "sitename", "followers", "subscribers", "facebook", "instagram", "twitter", "okid", "icq",
    }),
    "work": ("briefcase", {
        "company", "companyname", "jobtitle", "work", "department", "speciality", "salary", "income",
        "experience", "university", "school", "education", "position", "organization",
    }),
    "vehicle": ("car", {
        "autonumber", "vehiclemodel", "vehicleyear", "bodynumber", "enginenumber", "enginehorsepower", "vin",
        "autobrand", "color", "plate", "oldautonumber", "autotype",
    }),
    "finance": ("wallet", {
        "amount", "balance", "currency", "price", "cardtype", "paymenttype", "creditcard", "cardnumber",
        "points",
    }),
    "document": ("id-card", set(_ID_KEYS) | {"issuedby", "doctype", "passportissuedby"}),
    "network": ("globe", {"ip", "browser", "useragent", "ipaddress", "lastip"}),
}
_CATEGORY_ORDER = ("person", "phone", "email", "address", "date", "social", "work", "vehicle", "finance",
                   "document", "network", "other")
_ADDRESS_ORDER = ("country", "postcode", "zip", "region", "state", "district", "city", "location", "street",
                  "house", "building", "apartment")


def clean_text(value) -> str:
    text = _SYMBOLS.sub("", str(value if value is not None else ""))
    return " ".join(text.split())


def normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(key).casefold())


def _base_key(key: str) -> str:
    base = normalize_key(re.sub(r"\(.*?\)", "", str(key)))
    return re.sub(r"\d+$", "", base) or base


def humanize_key(key: str) -> str:
    raw = clean_text(key)
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", raw)
    return spaced[:1].upper() + spaced[1:].lower() if spaced else raw


def is_dropped(key: str) -> bool:
    normalized = normalize_key(key)
    base = _base_key(key)
    if base in _DROP_EXACT or normalized in _DROP_EXACT:
        return True
    if "(hash)" in str(key).casefold():
        return True
    return normalized.startswith(_DROP_PREFIXES)


def is_credential(key: str) -> bool:
    return normalize_key(key).startswith(_CREDENTIAL_PREFIXES)


def mask_value(value: str, keep: int = 2) -> str:
    compact = re.sub(r"\s", "", value)
    if len(compact) <= keep:
        return "•" * len(compact)
    return "•" * min(8, len(compact) - keep) + compact[-keep:]


def mask_card(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) < 4:
        return "•••• ••••"
    return "•••• " + digits[-4:]


def category_for(key: str) -> str:
    base = _base_key(key)
    for name, (_, keys) in CATEGORIES.items():
        if base in keys:
            return name
    if "phone" in base:
        return "phone"
    if "email" in base or base.endswith("mail"):
        return "email"
    if "address" in base:
        return "address"
    if "date" in base or "unix" in str(key).casefold():
        return "date"
    if "name" in base:
        return "person"
    return "other"


def icon_for(category: str) -> str:
    return CATEGORIES.get(category, ("info", set()))[0]


def format_date(key: str, value: str) -> str:
    if "unix" in str(key).casefold() or (re.fullmatch(r"\d{10}|\d{13}", value) and category_for(key) == "date"):
        try:
            seconds = int(value[:10])
            return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%d %H:%M")
        except (ValueError, OverflowError, OSError):
            return value
    return value
