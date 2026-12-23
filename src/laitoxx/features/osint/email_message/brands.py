from __future__ import annotations

import re

from .parser import organization

# I list other real domains next to a brand; the domain named exactly as the brand is accepted in any zone.
BRANDS: dict[str, tuple[str, ...]] = {
    "paypal": ("paypalobjects.com",), "google": ("youtube.com", "gmail.com", "goo.gl", "withgoogle.com"),
    "microsoft": ("office.com", "live.com", "outlook.com", "microsoftonline.com", "office365.com", "sharepoint.com", "azure.com", "xbox.com"),
    "facebook": ("facebookmail.com", "fb.com", "meta.com"), "instagram": ("facebookmail.com", "meta.com"),
    "whatsapp": ("facebookmail.com", "meta.com"), "netflix": (), "linkedin": (), "spotify": (), "dropbox": ("dropboxmail.com",),
    "docusign": (), "coinbase": (), "binance": ("bnbchain.org",), "metamask": (), "github": ("githubusercontent.com", "githubassets.com"),
    "roblox": ("rbx.com",), "steampowered": ("steamcommunity.com",), "steamcommunity": ("steampowered.com",),
    "aliexpress": ("alibaba.com",), "gosuslugi": (), "sberbank": ("sber.ru",), "tinkoff": ("tbank.ru",), "wildberries": ("wb.ru",),
    "privatbank": (), "monobank": (), "novaposhta": ("novapost.com",), "ukrposhta": (), "vkontakte": ("vk.com",),
    "apple": ("icloud.com", "me.com"), "amazon": ("amazonses.com", "amazonaws.com", "aws.com", "media-amazon.com"),
    "telegram": ("t.me",), "steam": ("steampowered.com", "steamcommunity.com"), "yandex": ("ya.ru",), "avito": (), "ozon": (), "ebay": (),
}
# I accept these only next to service words, because they are also ordinary words or parts of other names.
_COMMON = {"apple", "amazon", "telegram", "steam", "avito", "ozon", "ebay", "yandex"}
_SERVICE = {
    "account", "accounts", "alert", "alerts", "auth", "bank", "billing", "bonus", "care", "center", "com", "customer", "delivery", "gift", "help",
    "helpdesk", "id", "inc", "info", "login", "mail", "no", "noreply", "notification", "notifications", "official", "online", "order", "orders",
    "pay", "payment", "payments", "prize", "refund", "reply", "secure", "security", "service", "services", "signin", "store", "support", "team",
    "update", "verification", "verify", "wallet", "web", "поддержка", "служба", "безопасности", "безопасность", "банк", "команда", "доставка",
}
_SWAPS = (("0", "o"), ("3", "e"), ("4", "a"), ("5", "s"), ("7", "t"), ("8", "b"), ("rn", "m"), ("vv", "w"))
_ZONES = {"com", "net", "org", "ru", "ua", "co"}


def official(brand: str, domain: str) -> bool:
    owner = organization(domain)
    return owner.partition(".")[0] == brand or owner in BRANDS[brand]


def _plain(token: str) -> set[str]:
    # I read the digit 1 both as l and as i, since it replaces either of them.
    for fake, real in _SWAPS:
        token = token.replace(fake, real)
    return {token.replace("1", letter) for letter in "li"}


def _single(token: str) -> str:
    return re.sub(r"(.)\1+", r"\1", token)


def _named(tokens: list[str]) -> str:
    for brand in BRANDS:
        if brand in tokens and (brand not in _COMMON or all(token in _SERVICE or token == brand for token in tokens)):
            return brand
    return ""


def imitated(domain: str) -> tuple[str, str]:
    # I return the brand and the way of imitation: a changed spelling or the real name inside another domain.
    owner = organization(domain)
    tokens = [token for token in owner.partition(".")[0].split("-") if token]
    known = {name.partition(".")[0] for names in BRANDS.values() for name in names} | set(BRANDS)
    for token in tokens:
        for brand in BRANDS:
            if token in known or len(brand) < 5:
                continue
            if brand in _plain(token) or (len(token) - len(brand) in {1, 2} and _single(token) == _single(brand)):
                return brand, "lookalike"
    brand = _named(tokens)
    if brand and not official(brand, domain):
        return brand, "brand"
    labels = domain.casefold().strip(".").removesuffix(owner).strip(".").split(".")
    for label, zone in zip(labels, labels[1:], strict=False):
        if label in BRANDS and zone in _ZONES and not official(label, domain):
            return label, "brand"
    return "", ""


def claimed(name: str, domain: str) -> str:
    # I skip names such as "Ann via GitHub", because forums and trackers forward letters like that.
    tokens = re.findall(r"[^\W_]+", name.casefold())
    brand = "" if "via" in tokens else _named(tokens)
    return brand if brand and not official(brand, domain) else ""
