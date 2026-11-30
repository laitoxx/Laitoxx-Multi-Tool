from __future__ import annotations

import re

from ._negative_phrases_extended import EXTENDED_NEGATIVE_PHRASES
from ._negative_phrases_primary import PRIMARY_NEGATIVE_PHRASES

FALSE_POSITIVE_PHRASES: list[str] = [
    *PRIMARY_NEGATIVE_PHRASES,
    *EXTENDED_NEGATIVE_PHRASES,
]


HARD_TITLE_404: tuple[str, ...] = (
    "404",
    "not found",
    "page not found",
    "не найден",
    "nicht gefunden",
    "introuvable",
    "bulunamadı",
    "不存在",
    "ошибка 404",
)

SOFT_TITLE_BAD: tuple[str, ...] = (
    "error",
    "login",
    "signin",
    "signup",
    "search",
    "ошибка",
    "войти",
    "авторизация",
    "регистрация",
)


WAF_MARKERS: tuple[str, ...] = (

    "cloudflare",
    "cf-ray",
    "attention required",
    "enable javascript and cookies",
    "checking your browser",
    "just a moment",
    "ddos protection by cloudflare",

    "hcaptcha",
    "recaptcha",
    "please verify you are a human",
    "verify you are human",
    "i'm not a robot",
    "i am not a robot",

    "incapsula",
    "imperva",
    "request unsuccessful",

    "security check",
    "bot check",
    "please complete the security check",
    "access denied",
    "403 forbidden",
    "you have been blocked",
    "your ip has been blocked",
    "suspicious activity",
)


LOGIN_WALL_MARKERS: tuple[str, ...] = (

    "sign in to view",
    "log in to view",
    "login to view",
    "sign in to see",
    "log in to see",
    "you must be logged in",
    "please log in",
    "please sign in",
    "create an account to view",
    "register to view",
    "members only",
    "sign up to see",
    "join to view",
    "login required",
    "authentication required",

    "войдите чтобы просмотреть",
    "войдите, чтобы посмотреть",
    "войти для просмотра",
    "необходима авторизация",
    "зарегистрируйтесь чтобы просмотреть",
    "только для участников",
    "авторизуйтесь для просмотра",
    "требуется вход",
)


JS_REDIRECT_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r'<meta[^>]+http-equiv=["\']refresh["\']', re.IGNORECASE),
    re.compile(r'window\.location\s*(?:\.href\s*)?=\s*["\']', re.IGNORECASE),
    re.compile(r"window\.location\.replace\s*\(", re.IGNORECASE),
    re.compile(r"window\.location\.assign\s*\(", re.IGNORECASE),
    re.compile(r'document\.location\s*(?:\.href\s*)?=\s*["\']', re.IGNORECASE),
)


DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

MIN_PROFILE_BODY_SIZE = 3_000
