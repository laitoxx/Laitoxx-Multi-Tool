from .directory_parsers import RULES as DIRECTORY_RULES
from .directory_parsers import parse_directory
from .json_parsers import parse_json
from .parsing import found, page_guard, structured_contacts
from .phone_parsers import RULES as PHONE_RULES
from .phone_parsers import parse_phone
from .response_document import ResponseDocument


def parse_page(source, query, url, page):
    document = ResponseDocument(page.text)
    result, blocked = page_guard(source, query, url, page, document)
    if blocked:
        return result
    if source.parser in {"landing", "spa", "hudson"}:
        result.reason = "lookup_not_public" if source.parser == "landing" else "javascript_required"
        return result
    if page.status == 200 and (source.parser in {"duolingo", "github", "apnic", "wayback"} or source.id.startswith("kontrchk")):
        result = parse_json(source, result, page, document)
        if result.status != "unchecked":
            return result
    if page.status == 200:
        info, profiles = structured_contacts(document.jsonld, query, page.url)
        if info:
            return found(result, info, profiles)
    if source.id in PHONE_RULES:
        return parse_phone(source, result, page, document)
    if source.id in DIRECTORY_RULES:
        return parse_directory(source, result, page, document)
    if source.parser in {"apnic", "wayback"}:
        result.reason = "javascript_required"
    return result
