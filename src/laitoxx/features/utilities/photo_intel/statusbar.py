from __future__ import annotations

import re

CARRIERS = {
    "RU": ("mts", "мтс", "beeline", "билайн", "megafon", "мегафон", "tele2", "теле2", "yota", "йота", "tinkoff mobile",
           "т-мобайл", "sber mobile", "сбермобайл", "rostelecom", "ростелеком", "motiv", "мотив", "win mobile"),
    "UA": ("kyivstar", "київстар", "vodafone ua", "lifecell", "lifecell ua", "3mob", "intertelecom"),
    "BY": ("a1 by", "velcom", "life:)", "mts by"),
    "KZ": ("kcell", "activ", "beeline kz", "tele2 kz", "altel", "izi"),
    "UZ": ("ucell", "beeline uz", "mobiuz", "uzmobile", "humans"),
    "GE": ("magti", "geocell", "silknet", "beeline ge", "cellfie"),
    "AM": ("ucom", "viva-mts", "team telecom"),
    "AZ": ("azercell", "bakcell", "nar"),
    "KG": ("megacom", "o!", "beeline kg"),
    "TR": ("turkcell", "vodafone tr", "türk telekom", "turk telekom"),
    "US": ("verizon", "at&t", "t-mobile", "sprint", "us cellular", "cricket", "boost", "metro by t-mobile", "visible",
           "mint", "google fi", "xfinity mobile", "spectrum"),
    "CA": ("rogers", "bell", "telus", "fido", "koodo", "virgin plus", "freedom", "videotron"),
    "GB": ("ee", "o2-uk", "o2 - uk", "vodafone uk", "three", "3 uk", "giffgaff", "tesco mobile", "sky", "virgin"),
    "DE": ("telekom.de", "telekom.de", "vodafone.de", "o2 - de", "o2-de", "1&1", "congstar", "aldi talk", "blau"),
    "FR": ("orange f", "orange", "sfr", "bouygues", "free", "free mobile"),
    "ES": ("movistar", "orange es", "vodafone es", "yoigo", "masmovil", "digi"),
    "IT": ("tim", "vodafone it", "windtre", "wind tre", "iliad", "fastweb", "ho."),
    "NL": ("kpn", "vodafone nl", "odido", "t-mobile nl", "simyo", "lebara"),
    "PL": ("play", "plus", "orange pl", "t-mobile.pl", "heyah", "virgin mobile pl"),
    "CZ": ("o2-cz", "t-mobile cz", "vodafone cz"),
    "RO": ("orange ro", "vodafone ro", "digi.mobil", "telekom ro"),
    "IL": ("partner", "cellcom", "pelephone", "hot mobile", "golan telecom", "019"),
    "AE": ("etisalat", "du", "virgin mobile uae"),
    "SA": ("stc", "mobily", "zain sa"),
    "EG": ("vodafone eg", "orange eg", "etisalat eg", "we"),
    "IN": ("jio", "airtel", "vi india", "vodafone idea", "bsnl", "mtnl"),
    "PK": ("jazz", "zong", "telenor pk", "ufone"),
    "BD": ("grameenphone", "robi", "banglalink", "teletalk"),
    "CN": ("中国移动", "china mobile", "中国联通", "china unicom", "中国电信", "china telecom"),
    "JP": ("docomo", "au", "softbank", "rakuten", "ymobile", "y!mobile"),
    "KR": ("skt", "sk telecom", "kt", "lg u+", "lgu+"),
    "TW": ("chunghwa", "中華電信", "taiwan mobile", "台灣大哥大", "fareastone", "遠傳"),
    "HK": ("csl", "3hk", "smartone", "china mobile hk"),
    "SG": ("singtel", "starhub", "m1", "simba"),
    "MY": ("maxis", "celcom", "digi my", "u mobile", "unifi mobile"),
    "TH": ("ais", "dtac", "truemove", "truemove h"),
    "VN": ("viettel", "vinaphone", "mobifone", "vietnamobile"),
    "ID": ("telkomsel", "indosat", "xl", "tri", "smartfren", "axis"),
    "PH": ("globe", "smart", "dito", "tnt", "tm"),
    "AU": ("telstra", "optus", "vodafone au", "tpg", "boost mobile au", "amaysim"),
    "NZ": ("spark", "one nz", "2degrees", "skinny"),
    "BR": ("vivo", "claro br", "tim br", "oi"),
    "MX": ("telcel", "at&t mx", "movistar mx", "bait"),
    "AR": ("personal", "claro ar", "movistar ar"),
    "ZA": ("vodacom", "mtn", "cell c", "telkom"),
    "NG": ("mtn ng", "glo", "airtel ng", "9mobile"),
}
TWELVE_HOUR = {"US", "CA", "GB", "AU", "NZ", "IN", "PK", "BD", "PH", "EG", "SA", "AE", "MY", "IE", "MX", "CO", "KR", "TW"}
_DATE_FORMATS = (
    (re.compile(r"^\d{1,2}\.\d{1,2}(\.\d{2,4})?$"), ("RU", "UA", "BY", "KZ", "DE", "PL", "TR", "CZ", "FI", "NO", "AT", "CH")),
    (re.compile(r"^\d{1,2}/\d{1,2}(/\d{2,4})?$"), ("US", "GB", "FR", "ES", "IT", "BR", "AU", "IN", "MX")),
    (re.compile(r"^\d{4}[/.-]\d{1,2}[/.-]\d{1,2}$"), ("JP", "CN", "KR", "TW", "HU", "LT", "SE")),
    (re.compile(r"^\d{1,2}-\d{1,2}(-\d{2,4})?$"), ("NL", "DK", "IN")),
)
_LANGUAGES = (
    (re.compile(r"[а-яё]", re.I), ("RU", "UA", "BY", "KZ", "KG", "BG", "RS")),
    (re.compile(r"[іїєґ]", re.I), ("UA",)),
    (re.compile(r"[ğşıİ]"), ("TR", "AZ")),
    (re.compile(r"[぀-ヿ]"), ("JP",)),
    (re.compile(r"[가-힯]"), ("KR",)),
    (re.compile(r"[一-鿿]"), ("CN", "TW", "HK", "JP")),
    (re.compile(r"[؀-ۿ]"), ("SA", "AE", "EG", "IR", "PK")),
    (re.compile(r"[֐-׿]"), ("IL",)),
    (re.compile(r"[฀-๿]"), ("TH",)),
    (re.compile(r"[ąęłńśźż]", re.I), ("PL",)),
    (re.compile(r"[ăâîșț]", re.I), ("RO",)),
    (re.compile(r"[ñ¿¡]", re.I), ("ES", "MX", "AR")),
    (re.compile(r"[ãõç]", re.I), ("BR", "PT")),
    (re.compile(r"[äöüß]", re.I), ("DE", "AT", "CH")),
)


def _normalize(text: str) -> str:
    return " ".join(text.casefold().replace("_", " ").split())


def carrier_countries(name: str) -> list[str]:
    text = _normalize(name)
    if not text:
        return []
    exact = [code for code, names in CARRIERS.items() if text in names]
    if exact:
        return exact
    return [code for code, names in CARRIERS.items() if any(item in text or text in item for item in names if len(item) >= 3)]


def infer(carrier: str = "", clock: str = "", date_text: str = "", interface_text: str = "") -> dict:
    votes: dict[str, float] = {}
    reasons: list[str] = []

    def vote(codes, weight: float, reason: str) -> None:
        if not codes:
            return
        reasons.append(reason)
        for code in codes:
            votes[code] = votes.get(code, 0) + weight / len(codes) ** 0.5

    found = carrier_countries(carrier)
    vote(found, 4.0, f"carrier '{carrier}' -> {', '.join(found)}" if found else "")
    clock = clock.strip()
    if clock:
        twelve = bool(re.search(r"\b(am|pm)\b|午前|午後|오전|오후|上午|下午", clock, re.I)) or bool(re.fullmatch(r"(1[0-2]|[1-9]):\d{2}", clock))
        if twelve:
            vote(sorted(TWELVE_HOUR), 1.0, "12-hour clock")
        elif re.fullmatch(r"([01]?\d|2[0-3]):\d{2}", clock) and int(clock.split(":")[0]) >= 13:
            for code in list(votes):
                if code in TWELVE_HOUR:
                    votes[code] -= 1.0
            reasons.append("24-hour clock")
    if date_text.strip():
        for pattern, codes in _DATE_FORMATS:
            if pattern.match(date_text.strip()):
                vote(codes, 1.5, f"date format '{date_text.strip()}'")
                break
    sample = " ".join(part for part in (interface_text, date_text, carrier) if part)
    for pattern, codes in _LANGUAGES:
        if pattern.search(sample):
            vote(codes, 2.0, "interface script / language")
    ranked = sorted(({"country": code, "score": round(score, 2)} for code, score in votes.items() if score > 0),
                    key=lambda item: -item["score"])
    return {"ranked": ranked[:8], "reasons": [reason for reason in reasons if reason]}
