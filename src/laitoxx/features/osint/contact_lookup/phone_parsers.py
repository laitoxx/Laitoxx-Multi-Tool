from __future__ import annotations

import re

from .parsing import clean, found, no_data, query_present, visible_soup

RULES = {
    "antiagent": (".phone-info, #phone-info, .phone-list, table.ads", r"объявлений не найдено|нет объявлений"),
    "b2b": (".companies-list, .company-card, .search-results", r"ничего не найдено|компани[йи] не найдено"),
    "callfilter": (".mainInfo, .containerReviews .review:not(.reviewNew)", r"нет ни одного отзыва|отсутствуют отзывы"),
    "firmlist": (".phone-info, .company-item, .firm-item", r"ничего не найдено|организации не найдены"),
    "gigasim": (".number-review-wrap", r"на этот номер отзывов не найдено"),
    "ktozvonil": ("main dl, main [itemprop='review']", r"к этому номеру пока нет опубликованных отзывов"),
    "m2bomber": ("table.phones-table", r"ничего не найдено"),
    "mysmsbox": (".phone-info, .phone-reviews, [itemprop='review']", r"нет отзывов|отзывы отсутствуют"),
    "netrubi": (".phone-info, .phone-comments, [itemprop='review']", r"нет отзывов|отзывы отсутствуют"),
    "ruzvonok": (".phone-info, .comments-list, [itemprop='review']", r"нет отзывов|отзывы отсутствуют"),
    "spamcalls": (".number-info, #reviews, [itemprop='review']", r"user reports for the phone number are not \(no longer\) available|no reports"),
    "spravkainform": (".search-results, .company-item", r"по запросу.{0,80}ничего не найдено"),
    "spravportal": (".number-info, .phone-info, [itemprop='review']", r"отзывы отсутствуют|нет отзывов"),
    "sravni": ("main li, [itemprop='review']", r"регион телефона: не определ[её]н.*оператор связи: не определ[её]н"),
    "kto_zvonil_mne": (".phone-info, .comments, [itemprop='review']", r"нет отзывов|отзывы отсутствуют"),
    "zvonili": (".phone-info, .comments-list, [itemprop='review']", r"нет отзывов|отзывы отсутствуют"),
    "zvonkoff": (".sectionInfo__statsItem, .sectionReviews [itemprop='review']", r"нет отзывов|отзывы отсутствуют"),
    "kaspersky": ("[class*='NumberInfoWrapper_feature']", r"мало данных"),
    "ktozvonil_net": (".number-info, .phone-info, [itemprop='review']", r"no reviews|no reports"),
    "spravkaru": ("#mobile_phone_params > li", r"no results found"),
}
FIELDS = re.compile(r"(?:оператор(?: связи)?|регион(?: телефона)?|организация|тип номера|рейтинг|оценка|operator|region|rating)\s*:?\s*(.+)", re.I)
EMPTY = re.compile(r"^(?:не определ[её]н[ао]?|неизвестно|нет данных|загрузка\.{0,3}|loading\.{0,3}|[-\u2014]|0)$", re.I)


def parse_phone(source, result, page, document=None):
    soup = document.visible if document else visible_soup(page.text)
    text = clean(soup.get_text(" ", strip=True))

    full = document.visible_text if document else re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:150000]
    selector, negative = RULES[source.id]
    if source.id == "spamcalls" and page.status == 410 and re.search(negative, full, re.I):
        return no_data(result)
    if page.status != 200:
        result.reason = f"http_{page.status}"
        return result
    target = query_present(full[:12000], result.query)
    if source.id == "m2bomber":
        table = soup.select_one("table.phones-table")
        if table is not None:
            rows = [clean(row.get_text(" ")) for row in table.select("tbody tr") if row.select("td")]
            matches = [row for row in rows if query_present(row, result.query)]
            if matches:
                return found(result, matches)
            if not rows:
                return no_data(result)
    if not target:
        return result
    information = []
    if source.id == "zvonkoff":
        for node in soup.select(".sectionInfo__statsItemTitle"):
            value = clean(node.get_text(" ", strip=True))
            if value and not value.startswith("Рейтинг"):
                information.append(value)
    for node in soup.select(selector)[:40]:
        value = clean(node.get_text(" ", strip=True))
        match = FIELDS.search(value)
        if match and len(value) < 300 and not re.search(r"не определ[её]н|загрузка|н/a|n/a", value, re.I) and not EMPTY.fullmatch(match.group(1).strip()):
            information.append(value)
        elif node.get("itemprop") == "review" and value and not re.search(negative, value, re.I):
            information.append("Отзыв на странице номера: " + value)
        elif source.id == "callfilter" and "review" in node.get("class", []) and len(value) > 15:
            information.append("Отзыв на странице номера: " + value)
    if not information:
        information.extend(_target_records(source, soup, selector, result.query, negative))
    if information:
        return found(result, information)

    if source.id in {"ktozvonil", "sravni"}:
        for label in soup.find_all(["dt", "span", "div", "p"], limit=500):
            if not label.string or not re.fullmatch(r"Оператор(?: связи)?\s*:?|Регион(?: телефона)?\s*:?|Организация\s*:?", clean(label.string), re.I):
                continue
            sibling = label.find_next_sibling()
            value = clean(sibling.get_text(" ", strip=True)) if sibling else ""
            if value and len(value) < 200 and not EMPTY.fullmatch(value):
                information.append(f"{clean(label.string)}: {value}")
    if information:
        return found(result, information)
    if re.search(negative, full, re.I):
        return no_data(result)
    if "загрузка" in text.casefold():
        result.reason = "javascript_required"
    return result


def _target_records(source, soup, selector, query, negative):
    info = []
    for node in soup.select(selector)[:25]:
        value = clean(node.get_text(" ", strip=True))
        if len(value) < 15 or len(value) > 650 or re.search(negative, value, re.I):
            continue
        if source.id in {"antiagent", "b2b", "firmlist", "spravkainform"}:
            if query_present(value, query) and re.search(r"ИНН|ОГРН|адрес|объявлени", value, re.I):
                info.append(value)
        elif re.search(r"review|comment", " ".join(node.get("class", [])), re.I):
            body = node.select_one("[itemprop='reviewBody'], .review-text, .comment-text, .comment-body, .review__text, .review-content")
            if body is None:
                continue
            value = clean(body.get_text(" ", strip=True))
            if re.search(r"оставьте|добавьте|первый отзыв|add (?:a )?(?:review|comment)", value, re.I):
                continue
            numbers = re.findall(r"\+?[78][ (.-]*\d{3}[ ).-]*\d{3}[ .-]*\d{2}[ .-]*\d{2}", value)
            if all(query_present(number, query) for number in numbers):
                info.append("Отзыв на странице номера: " + value)
    return info
