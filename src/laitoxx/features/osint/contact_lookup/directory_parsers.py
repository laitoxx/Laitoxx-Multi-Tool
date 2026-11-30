import re

from .parsing import clean, found, no_data, query_present, safe_url, visible_soup

RULES = {
    "eecolog": ("main table, .search-results, .email-results", r"ничего не найдено|документы не найдены"),
    "scamsearch": ("#search-results, .search-results, .report-list", r"no reports found|no results found"),
    "viewdns": ("#null table, #results table", r"no domains found|0 domains found"),
    "whoisology": (".search-results, .results-table", r"no results found|no domains found"),
    "whoxy": ("table", r"owns 0 domain names"),
    "kontrchk_phone": ("#results-tbody", r"ничего не найдено"),
    "kontrchk_email": ("#results-tbody", r"ничего не найдено"),
    "okvedo_phone": ("main table, .search-results", r"\b0 записей по условиям"),
    "okvedo_email": ("main table, .search-results", r"\b0 записей по условиям"),
    "movizor": (".search-results, .phone-results, main table", r"ничего не найдено|номера не найдены"),
    "seldon": (".search-results, .company-card", r"ничего не найдено|компании не найдены"),
    "myspace": ("#searchResults .person, .searchResults .person", r"no results found|we couldn't find any results"),
    "mailru": (".profile, .b-profile", r"пользователь удал[её]н|пользователь не найден"),
    "gravatar": (".h-card", r"page not found|profile not found"),
    "calendar": (".calendar-container, #calendar-container", r""),
    "cleantalk": ("h1.search__title", r""),
}


def parse_directory(source, result, page, document=None):
    soup = document.visible if document else visible_soup(page.text)
    full = document.visible_text if document else re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:150000]
    selector, negative = RULES[source.id]

    if source.id == "gravatar" and page.status == 404 and re.search(negative, full, re.I):
        return no_data(result)
    if page.status != 200:
        result.reason = f"http_{page.status}"
        return result
    target = query_present(full[:20000], result.query)
    if source.id == "cleantalk" and target:
        heading = soup.select_one(selector)
        if heading and query_present(heading.get_text(), result.query):
            value = clean(heading.get_text(" "))
            if re.search(r"is (?:fake|real)|spam|blacklist", value, re.I):
                return found(result, ["Оценка репутации источником: " + value])
    if source.id == "whoxy" and target:
        count = re.search(r"owns ([\d,]+) domain names", full, re.I)
        if count:
            n = int(count.group(1).replace(",", ""))
            if not n:
                return no_data(result)
            records = _rows(soup, selector)
            return found(result, [f"Доменов по данным источника: {n}", *records])
    if target and negative and re.search(negative, full, re.I):
        return no_data(result)
    if source.id in {"calendar", "gravatar", "mailru", "myspace"}:
        return _profile(source, result, soup, selector, target)
    if target:
        rows = _rows(soup, selector)
        # I require the exact contact or a registry identifier before accepting a directory result.
        rows = [r for r in rows if query_present(r, result.query) or re.search(r"(?:ИНН|ОГРН)\s*:?\s*\d{10,15}", r)]
        if rows:
            return found(result, rows)
    if source.id.startswith("kontrchk") or source.id in {"calendar", "myspace"}:
        result.reason = "javascript_required"
    return result


def _rows(soup, selector):
    rows = []
    for node in soup.select(selector)[:25]:
        children = node.select("tr:has(td)") or [node]
        rows.extend(clean(child.get_text(" ", strip=True)) for child in children[:25])
    return [r for r in rows if 15 < len(r) < 1200][:20]


def _profile(source, result, soup, selector, target):
    profiles = []
    for card in soup.select(selector)[:8]:

        if source.id == "calendar":
            result.reason = "unrecognized_response"
            continue
        if not target and source.id not in {"gravatar", "mailru"}:
            continue
        name = card.select_one(".p-name, .fn, [itemprop='name'], .profile-name, .name")
        if not name or not clean(name.get_text()):
            continue
        avatar = card.select_one("img.u-photo, img.photo, img[itemprop='image'], img.avatar")
        profiles.append({"name": clean(name.get_text()), "url": result.final_url,
                         "avatar_url": safe_url(avatar.get("src"), result.final_url) if avatar else "",
                         "association": "username_lead" if source.id == "mailru" else "source_search_result"})
    return found(result, ["Публичный профиль: " + p["name"] for p in profiles], profiles)
