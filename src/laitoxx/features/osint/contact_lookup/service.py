from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from .catalog import EMAIL_SOURCES, PHONE_SOURCES, lookup_url, normalize_query
from .followups import followup_url, parse_public_api
from .models import LookupCancelled, LookupResult
from .parsers import parse_page
from .registration import check_registration, registration_sources
from .transport import FetchError, Transport


def sources_for(kind):
    if kind not in {"phone", "email"}:
        raise ValueError("Unknown contact kind")
    return PHONE_SOURCES if kind == "phone" else EMAIL_SOURCES


def lookup_source(source, query, cancelled=None, transport_factory=Transport):
    url = lookup_url(source, query)
    result = LookupResult(source.id, source.name, query, url, reason="not_applicable")
    if not url:
        return result
    client = transport_factory(cancelled)
    try:
        if source.parser == "registration":
            return check_registration(source, query, client)
        page = client.get(url)
        result = parse_page(source, query, url, page)
        endpoint = followup_url(source, query, url)
        if endpoint and result.status == "unchecked" and result.reason in {"unrecognized_response", "javascript_required"}:
            result.evidence.append({"url": endpoint, "type": "public_api_request"})
            api_page = client.get(endpoint)
            api_result = parse_page(source, query, url, api_page)
            if api_result.reason not in {"challenge", "authentication_required"} and api_page.status == 200:
                api_result = parse_public_api(source, api_result, api_page)
            api_result.evidence.insert(0, {"url": page.url, "http_status": page.status, "type": "lookup_page"})
            result = api_result
        return result
    except LookupCancelled:
        raise
    except FetchError as error:
        result.status, result.reason = "unchecked", str(error)
        return result
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        result.status, result.reason = "unchecked", "unrecognized_response"
        return result
    finally:
        client.close()


def lookup_contacts(value, kind, *, source_ids=None, registration=False, cancelled=None, on_result=None):
    query = normalize_query(value, kind)
    cancelled = cancelled or (lambda: False)
    sources = [s for s in sources_for(kind) if source_ids is None or s.id in source_ids]
    if registration:
        sources += registration_sources(kind)
    results = []
    iterator = iter(sources)
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="contact-lookup") as pool:
        pending = set()
        for _ in range(min(4, len(sources))):
            if cancelled():
                break
            pending.add(pool.submit(lookup_source, next(iterator), query, cancelled))
        while pending:
            finished, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
            for future in finished:
                try:
                    result = future.result()
                except LookupCancelled:
                    continue
                if not cancelled():
                    results.append(result.to_dict())
                    if on_result:
                        on_result(result)
            if cancelled():
                for future in pending:
                    future.cancel()
                break
            for _ in finished:
                source = next(iterator, None)
                if source:
                    pending.add(pool.submit(lookup_source, source, query, cancelled))
    return {"query": query, "kind": kind, "cancelled": cancelled(), "results": results,
            "source_count": len(sources)}


def print_result(result):
    from .presentation import reason_text, status_text

    print(f"[{status_text(result.status)}] {result.source}: {reason_text(result.reason)}")
    for value in result.information:
        print("  " + value)
    print("  " + result.url)


def phone_osint(value=None):
    return lookup_contacts(value if value is not None else input(), "phone", on_result=print_result)
