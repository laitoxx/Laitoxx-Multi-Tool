from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests

from laitoxx.shared.execution import JobControl, ProgressEvent

from ..domain_intelligence import _tls_profile
from . import history, probes
from .findings import evaluate, parse_cookie, rate
from .page import decode_body, parse_page
from .technologies import detect_technologies
from .transport import PAGE_BYTES, Client, Reply, is_untrusted, normalize_url, origin, same_site

Progress = Callable[[ProgressEvent], None]


def _empty(url: str, deep: bool) -> dict:
    return {
        "url": url, "deep": deep, "collected_at": datetime.now(UTC).isoformat(), "score": 0, "grade": "F",
        "findings": [], "response": {}, "tls": {}, "untrusted_certificate": False, "https_upgrade": {},
        "cookies": [], "technologies": [], "public_files": {}, "exposed_files": [], "cors": [], "open_redirects": [],
        "checked": [], "errors": {}, "comparison": None, "history": [],
    }


def _open_page(client: Client, url: str, explicit: bool) -> tuple[Reply | None, bool, str]:
    candidates = [url] if explicit else [url, url.replace("https://", "http://", 1)]
    untrusted, message = False, ""
    for candidate in candidates:
        try:
            return client.get(candidate, limit=PAGE_BYTES, follow=True), untrusted, message
        except requests.exceptions.SSLError as error:
            untrusted = untrusted or is_untrusted(error)
            message = message or str(error)
        except requests.exceptions.RequestException as error:
            message = message or str(error)
    return None, untrusted, message


def _describe_page(passport: dict, reply: Reply) -> None:
    markup = decode_body(reply.body, reply.headers.get("content-type", ""))
    page = parse_page(markup)
    active, passive = page.insecure_assets(reply.url)
    cookies = {cookie["name"]: cookie for cookie in map(parse_cookie, reply.set_cookies) if cookie["name"]}
    passport["cookies"] = list(cookies.values())
    passport["response"] = {
        "status": reply.status, "reason": reply.reason, "final_url": reply.url, "elapsed_ms": reply.elapsed_ms,
        "title": page.title, "redirects": reply.redirects,
        # I leave cookie values out because the passport is stored and exported.
        "headers": {name: value for name, value in reply.headers.items() if name != "set-cookie"},
        "mixed_active": active[:50], "mixed_passive": passive[:50],
    }
    names = [name.casefold() for name in cookies]
    passport["technologies"] = detect_technologies(reply.headers, names, page, markup, reply.status)


def _jobs(client: Client, passport: dict, reply: Reply, control: JobControl) -> dict[str, Callable]:
    # I keep probing the requested site when it forwards visitors to somebody else's address.
    page_url = reply.url if same_site(reply.url, passport["url"]) else passport["url"]
    base, parts = origin(page_url), urlsplit(page_url)
    detected = {item["name"] for item in passport["technologies"] if item["category"] == "cms"}
    jobs = {
        "public": lambda: probes.probe_public_files(client, base),
        "cms": lambda: probes.probe_cms_version(client, base, detected),
    }
    if parts.scheme == "https":
        jobs["tls"] = lambda: _tls_profile(parts.hostname, parts.port or 443)
        if parts.port in (None, 443):
            jobs["upgrade"] = lambda: probes.probe_https_upgrade(client, base)
    if passport["deep"]:
        jobs["files"] = lambda: probes.probe_files(client, base, control.checkpoint)
        jobs["cors"] = lambda: probes.probe_cors(client, page_url)
        jobs["redirects"] = lambda: probes.probe_open_redirect(client, page_url, control.checkpoint)
    return jobs


_FIELDS = {
    "public": "public_files", "tls": "tls", "upgrade": "https_upgrade", "files": "exposed_files",
    "cors": "cors", "redirects": "open_redirects",
}


def _apply_cms(passport: dict, result: dict) -> None:
    if not result:
        return
    for item in passport["technologies"]:
        if item["name"] == result["name"]:
            item["version"] = item["version"] or result["version"]
            return
    passport["technologies"].append(
        {"name": result["name"], "category": "cms", "version": result["version"], "evidence": result["source"]}
    )


def _run_jobs(passport: dict, jobs: dict[str, Callable], control: JobControl, progress: Progress) -> None:
    executor = ThreadPoolExecutor(max_workers=6, thread_name_prefix="site-passport")
    try:
        futures = {executor.submit(function): name for name, function in jobs.items()}
        for completed, future in enumerate(as_completed(futures), 1):
            control.checkpoint()
            name = futures[future]
            try:
                result = future.result()
            except probes.ProbeError as error:
                # I keep what was found but leave the area unchecked so the comparison ignores it.
                passport["errors"][name] = str(error)
                passport[_FIELDS[name]] = error.partial
            except (requests.exceptions.RequestException, OSError, ValueError) as error:
                passport["errors"][name] = str(error)[:300]
            else:
                passport["checked"].append(name)
                if name == "cms":
                    _apply_cms(passport, result)
                else:
                    passport[_FIELDS[name]] = result
            progress(ProgressEvent("checks", completed + 1, len(jobs) + 1, item=name))
    finally:
        # I do not wait for running requests so cancelling stays immediate; their timeouts end them.
        executor.shutdown(wait=False, cancel_futures=True)


def collect_site_passport(
    value: str,
    *,
    deep: bool = True,
    progress: Progress | None = None,
    control: JobControl | None = None,
    history_dir: Path | None = None,
    remember: bool = True,
) -> dict:
    url, explicit = normalize_url(value)
    control, progress = control or JobControl(), progress or (lambda _event: None)
    passport = _empty(url, deep)
    progress(ProgressEvent("page", 0, 0, item=url))
    client = Client()
    try:
        reply, passport["untrusted_certificate"], message = _open_page(client, url, explicit)
        control.checkpoint()
        if reply is None:
            if not passport["untrusted_certificate"]:
                raise ConnectionError(message or "The website did not answer")
            passport["errors"]["response"] = message[:300]
        else:
            _describe_page(passport, reply)
            passport["checked"].append("response")
            _run_jobs(passport, _jobs(client, passport, reply, control), control, progress)
    finally:
        client.close()
    if passport["untrusted_certificate"]:
        passport["checked"].append("tls")
    passport["checked"] = sorted(set(passport["checked"]))
    passport["findings"] = evaluate(passport)
    passport["score"], passport["grade"] = rate(passport["findings"])
    if remember:
        _remember(passport, history_dir)
    return passport


def _remember(passport: dict, directory: Path | None) -> None:
    runs, current = history.load_runs(passport["url"], directory), history.snapshot(passport)
    if runs:
        passport["comparison"] = history.compare(runs[-1], current)
    passport["history"] = [{key: run[key] for key in ("collected_at", "score", "grade")} for run in [*runs, current]]
    try:
        history.save_run(passport["url"], current, directory)
    except OSError:
        logging.warning("The site passport could not be stored", exc_info=True)
