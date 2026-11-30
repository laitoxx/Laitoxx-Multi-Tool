import re

from .parsing import clean, found


def parse_calendar(result, page):
    text = page.text.replace("\r\n", "\n")
    text = re.sub(r"\n[ \t]", "", text)
    if not text.startswith("BEGIN:VCALENDAR") or "END:VCALENDAR" not in text:
        return result
    name = re.search(r"^X-WR-CALNAME:(.+)$", text, re.M)
    info = ["Публичный календарь доступен по адресу email."]
    if name:
        info.append("Название: " + clean(name.group(1)))
    info.append(f"Событий в ответе: {text.count('BEGIN:VEVENT')}")
    return found(result, info)
