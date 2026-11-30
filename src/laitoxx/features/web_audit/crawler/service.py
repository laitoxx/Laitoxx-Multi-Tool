from __future__ import annotations

import hashlib
import threading
import time
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import UTC, datetime
from urllib.parse import urlsplit

import requests

from laitoxx.shared.execution import (
    JobControl,
    OperationCancelled,
    OperationIssue,
    ProgressCallback,
    ProgressEvent,
    emit_progress,
)

from .models import CrawlConfig, CrawlPage, CrawlReport
from .parser import _STATIC_SUFFIXES, is_endpoint_like, parse_html, parse_script
from .url_policy import CrawlScope, normalize_url

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36"
)
_ROBOTS_AGENT = "Laitoxx-Web-Crawler"
_HTML_TYPES = ("text/html", "application/xhtml+xml")
_SCRIPT_TYPES = ("application/javascript", "text/javascript", "application/x-javascript", "application/ecmascript")
_SCRIPT_SUFFIXES = (".js", ".mjs")
_SKIP_SUFFIXES = _STATIC_SUFFIXES + (
    ".pdf", ".zip", ".rar", ".7z", ".gz", ".tar", ".exe", ".msi", ".dmg", ".apk", ".iso", ".doc", ".docx",
    ".xls", ".xlsx", ".ppt", ".pptx", ".avi", ".mov", ".mkv",
)


def _path_of(url: str) -> str:
    return urlsplit(url).path.casefold()


def _base_domain(url: str) -> str:
    host = (urlsplit(url).hostname or "").casefold()
    return ".".join(host.split(".")[-2:])


class WebCrawlerService:


    def __init__(
        self,
        config: CrawlConfig,
        progress: ProgressCallback | None = None,
        control: JobControl | None = None,
        page_callback: Callable[[CrawlPage], None] | None = None,
    ) -> None:
        self.config = config.validated()
        self.progress = progress
        self.control = control or JobControl()
        self.page_callback = page_callback
        seed = normalize_url(config.seed_url, query_policy=config.query_policy)
        if not seed:
            raise ValueError("Enter a valid HTTP or HTTPS URL")
        self.seed_url = seed
        self.scope = CrawlScope(seed, config.scope)
        self.user_agent = config.user_agent.strip() or _USER_AGENT
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._robots_rules: list[str] = []
        self._robots_sitemaps: list[str] = []
        self._robots_lock = threading.Lock()
        self._hashes: dict[str, str] = {}
        self._hash_lock = threading.Lock()

    def _new_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )
        return session

    def _read_bounded(self, response: requests.Response) -> tuple[bytes, bool]:
        chunks: list[bytes] = []
        total = 0
        truncated = False
        for chunk in response.iter_content(chunk_size=65536):
            if not chunk:
                continue
            remaining = self.config.max_response_bytes - total
            if remaining <= 0:
                truncated = True
                break
            chunks.append(chunk[:remaining])
            total += min(len(chunk), remaining)
            if len(chunk) > remaining:
                truncated = True
                break
        return b"".join(chunks), truncated

    def _robots_parser(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parsed = urlsplit(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        with self._robots_lock:
            if origin in self._robots:
                return self._robots[origin]
        result = None
        try:
            with self._new_session() as session:
                response = session.get(f"{origin}/robots.txt", timeout=self.config.timeout)
                content_type = response.headers.get("Content-Type", "").casefold()
                text = response.text if response.status_code < 400 else ""
                if text and "html" not in content_type and not text.lstrip().startswith("<"):
                    parser = urllib.robotparser.RobotFileParser()
                    parser.set_url(response.url)
                    parser.parse(text.splitlines())
                    result = parser
                    rules = []
                    for line in text.splitlines():
                        key, _, value = line.partition(":")
                        if key.strip().casefold() in {"disallow", "allow"} and value.strip():
                            rules.append(f"{key.strip().capitalize()}: {value.split('#', 1)[0].strip()}")
                    with self._robots_lock:
                        self._robots_rules.extend(rule for rule in rules if rule not in self._robots_rules)
                        self._robots_sitemaps.extend(parser.site_maps() or [])
        except requests.RequestException:
            result = None
        with self._robots_lock:
            self._robots[origin] = result
        return result

    def _allowed_by_robots(self, url: str) -> bool:
        if not self.config.respect_robots:
            return True
        parser = self._robots_parser(url)
        if parser is None:
            return True
        return parser.can_fetch(_ROBOTS_AGENT, url)

    def _sitemap_urls(self) -> list[str]:
        if not self.config.use_sitemap:
            return []
        parsed = urlsplit(self.seed_url)
        candidates = [f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"]
        robots = self._robots_parser(self.seed_url)
        if robots is not None and robots.site_maps():
            candidates.extend(robots.site_maps() or [])
        found: list[str] = []
        visited_sitemaps: set[str] = set()
        self.found_sitemaps: list[str] = []

        def read_sitemap(sitemap_url: str, depth: int = 0) -> None:
            normalized_sitemap = normalize_url(sitemap_url, self.seed_url, self.config.query_policy)
            if (
                not normalized_sitemap
                or normalized_sitemap in visited_sitemaps
                or len(visited_sitemaps) >= 50
                or not self.scope.contains(normalized_sitemap)
                or depth > 2
                or len(found) >= self.config.max_pages
            ):
                return
            visited_sitemaps.add(normalized_sitemap)
            try:
                with self._new_session() as session:
                    response = session.get(normalized_sitemap, timeout=self.config.timeout, stream=True)
                    response.raise_for_status()
                    content, _ = self._read_bounded(response)
                if content.lstrip()[:15].lower().startswith((b"<!doctype html", b"<html")):
                    return
                root = ET.fromstring(content)
            except (requests.RequestException, ET.ParseError, ValueError):
                return
            self.found_sitemaps.append(normalized_sitemap)
            root_kind = root.tag.rsplit("}", 1)[-1].casefold()
            locations = [
                element.text.strip()
                for element in root.iter()
                if element.tag.rsplit("}", 1)[-1].casefold() == "loc" and element.text
            ]
            if root_kind == "sitemapindex":
                for location in locations[:50]:
                    read_sitemap(location, depth + 1)
                return
            for location in locations:
                normalized = normalize_url(location, self.seed_url, self.config.query_policy)
                if normalized and self.scope.contains(normalized) and normalized not in found:
                    found.append(normalized)
                if len(found) >= self.config.max_pages:
                    break

        for candidate in dict.fromkeys(candidates):
            read_sitemap(candidate)
        return found

    def _register_hash(self, page: CrawlPage, content: bytes) -> None:
        if not content:
            return
        digest = hashlib.sha1(content).hexdigest()
        page.content_hash = digest
        key = page.final_url or page.url
        with self._hash_lock:
            first = self._hashes.setdefault(digest, key)
        if first != key:
            page.duplicate_of = first

    def _apply_script(self, page: CrawlPage, content: bytes, encoding: str) -> None:
        extracted = parse_script(content.decode(encoding, errors="replace"), page.final_url or page.url)
        page.secrets = extracted["secrets"]
        page.emails = extracted["emails"]
        self._classify_paths(page, extracted["paths"])

    def _classify_paths(self, page: CrawlPage, paths: list[str]) -> None:
        endpoints = set(page.endpoints)
        external = set(page.external_endpoints)
        for raw in paths:
            normalized = normalize_url(raw, page.final_url or page.url, "keep")
            if not normalized:
                continue
            if normalized in {page.url, page.final_url}:
                continue
            if self.scope.contains(normalized):
                endpoints.add(normalized)
            elif is_endpoint_like(normalized) or "api" in (urlsplit(normalized).hostname or ""):
                external.add(normalized)
        page.endpoints = sorted(endpoints)[:500]
        page.external_endpoints = sorted(external)[:300]

    def _fetch_page(self, url: str, depth: int, parent_url: str, source: str = "link") -> CrawlPage:
        self.control.checkpoint()
        page = CrawlPage(url=url, depth=depth, parent_url=parent_url, source=source)
        if source != "seed" and not self._allowed_by_robots(url):
            page.blocked_by_robots = True
            return page
        if self.config.request_delay:
            time.sleep(self.config.request_delay)
        started = time.perf_counter()
        current = url
        allowed_types = tuple(self.config.allowed_content_types)
        if source == "script":
            allowed_types += _SCRIPT_TYPES
        try:
            with self._new_session() as session:
                for _ in range(self.config.max_redirects + 1):
                    self.control.checkpoint()
                    response = session.get(
                        current,
                        timeout=self.config.timeout,
                        allow_redirects=False,
                        stream=True,
                    )
                    if 300 <= response.status_code < 400 and response.headers.get("Location"):
                        target = normalize_url(
                            response.headers["Location"],
                            current,
                            self.config.query_policy,
                        )
                        response.close()
                        if not target:
                            page.error = "Redirect target is not a valid HTTP URL"
                            break
                        page.redirect_chain.append(target)
                        if not self.scope.contains(target):
                            page.status = response.status_code
                            page.final_url = target
                            page.error = "Redirect left the selected crawl scope"
                            break
                        current = target
                        continue
                    page.status = response.status_code
                    page.final_url = normalize_url(response.url, query_policy=self.config.query_policy) or current
                    page.content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().casefold()
                    if page.content_type and not any(page.content_type.startswith(allowed) for allowed in allowed_types):
                        advertised = response.headers.get("Content-Length", "")
                        page.content_length = int(advertised) if advertised.isdigit() else 0
                        response.close()
                        break
                    content, page.truncated = self._read_bounded(response)
                    page.content_length = len(content)
                    encoding = response.encoding or "utf-8"
                    headers = dict(response.headers)
                    response.close()
                    self._register_hash(page, content)
                    if source == "script" or page.content_type.startswith(_SCRIPT_TYPES):
                        if not page.duplicate_of and page.status < 400:
                            self._apply_script(page, content, encoding)
                        break
                    if page.content_type.startswith(_HTML_TYPES) or not page.content_type:
                        if page.duplicate_of and source in {"script", "sitemap"}:
                            break
                        extracted = parse_html(content.decode(encoding, errors="replace"), page.final_url, headers)
                        for key, value in extracted.items():
                            if key not in {"raw_links", "script_paths"}:
                                setattr(page, key, value)
                        internal: set[str] = set()
                        external: set[str] = set()
                        for raw_link in extracted["raw_links"]:
                            normalized = normalize_url(raw_link, page.final_url, self.config.query_policy)
                            if not normalized:
                                continue
                            (internal if self.scope.contains(normalized) else external).add(normalized)
                        page.internal_links = sorted(internal)
                        page.external_links = sorted(external)
                        self._classify_paths(page, extracted["script_paths"])
                    break
                else:
                    page.error = "Redirect limit exceeded"
        except OperationCancelled:
            raise
        except requests.exceptions.SSLError as error:
            page.error = f"TLS error: {str(error)[:200]}"
        except requests.Timeout:
            page.error = "Request timed out"
        except requests.ConnectionError as error:
            page.error = f"Connection failed: {str(error)[:200]}"
        except requests.RequestException as error:
            page.error = str(error)[:300]
        except Exception as error:
            page.error = f"Parser error: {error}"
        page.response_ms = (time.perf_counter() - started) * 1000
        return page

    def _children(self, page: CrawlPage) -> list[tuple[str, str]]:
        if page.error or page.blocked_by_robots or page.duplicate_of:
            return []
        children: list[tuple[str, str]] = []
        for link in page.internal_links:
            path = _path_of(link)
            if path.endswith(_SCRIPT_SUFFIXES):
                children.append((link, "script"))
            elif not path.endswith(_SKIP_SUFFIXES):
                children.append((link, "link"))
        if self.config.analyze_scripts:
            for script in page.scripts:
                normalized = normalize_url(script, page.final_url or page.url, "keep")
                if normalized and (
                    self.scope.contains(normalized) or _base_domain(normalized) == _base_domain(self.seed_url)
                ):
                    children.append((normalized, "script"))
        if self.config.follow_script_paths:
            for endpoint in page.endpoints:
                path = _path_of(endpoint)
                if path.endswith(_SCRIPT_SUFFIXES):
                    if self.config.analyze_scripts:
                        children.append((endpoint, "script"))
                elif not path.endswith(_SKIP_SUFFIXES):
                    normalized = normalize_url(endpoint, query_policy=self.config.query_policy)
                    if normalized:
                        children.append((normalized, "script-path"))
        return children

    def run(self) -> CrawlReport:


        started = time.monotonic()
        report = CrawlReport(seed_url=self.seed_url)
        queue: deque[tuple[str, int, str, str]] = deque([(self.seed_url, 0, "", "seed")])
        queued = {self.seed_url}
        completed_urls: set[str] = set()
        pages_done = 0
        scripts_queued = 0
        self.found_sitemaps = []
        try:
            self.control.checkpoint()
            for sitemap_url in self._sitemap_urls():
                if sitemap_url not in queued and len(queued) < self.config.max_pages:
                    queue.append((sitemap_url, 1, self.seed_url, "sitemap"))
                    queued.add(sitemap_url)
            emit_progress(self.progress, ProgressEvent("crawl", 0, self.config.max_pages, "Crawl started"))
            with ThreadPoolExecutor(max_workers=self.config.concurrency, thread_name_prefix="web-crawler") as executor:
                running: dict = {}
                while queue or running:
                    self.control.checkpoint()
                    while queue and len(running) < self.config.concurrency:
                        url, depth, parent, source = queue.popleft()
                        if url in completed_urls:
                            continue
                        if source != "script" and pages_done + sum(
                            1 for item in running.values() if item[3] != "script"
                        ) >= self.config.max_pages:
                            continue
                        running[executor.submit(self._fetch_page, url, depth, parent, source)] = (
                            url,
                            depth,
                            parent,
                            source,
                        )
                    if not running:
                        continue
                    done, _ = wait(list(running), timeout=0.5, return_when=FIRST_COMPLETED)
                    for future in done:
                        url, depth, parent, source = running.pop(future)
                        self.control.checkpoint()
                        try:
                            page = future.result()
                        except OperationCancelled:
                            raise
                        except Exception as error:
                            page = CrawlPage(url=url, depth=depth, parent_url=parent, error=str(error), source=source)
                        report.pages.append(page)
                        if source != "script":
                            pages_done += 1
                        completed_urls.add(page.url)
                        if page.final_url:
                            completed_urls.add(page.final_url)
                        canonical = normalize_url(
                            page.canonical_url,
                            page.final_url or page.url,
                            self.config.query_policy,
                        )
                        if canonical and self.scope.contains(canonical):
                            completed_urls.add(canonical)
                        if self.page_callback is not None:
                            try:
                                self.page_callback(page)
                            except Exception:
                                pass
                        for link, kind in self._children(page):
                            if link in queued:
                                continue
                            if kind == "script":
                                if scripts_queued >= self.config.max_scripts:
                                    continue
                                scripts_queued += 1
                                queue.append((link, page.depth, page.final_url or page.url, "script"))
                            elif page.depth < self.config.max_depth and len(queued) < self.config.max_pages * 4:
                                queue.append((link, page.depth + 1, page.final_url or page.url, kind))
                            else:
                                continue
                            queued.add(link)
                        emit_progress(
                            self.progress,
                            ProgressEvent(
                                "crawl",
                                pages_done,
                                self.config.max_pages,
                                f"Queue: {len(queue)}",
                                page.url,
                            ),
                        )
                    if pages_done >= self.config.max_pages and not any(
                        item[3] == "script" for item in queue
                    ) and not running:
                        break
        except OperationCancelled:
            report.cancelled = True
        except Exception as error:
            report.issues.append(OperationIssue("crawler", str(error), "crawl_error", False))
        with self._robots_lock:
            report.robots_rules = list(self._robots_rules)
            report.sitemaps = list(dict.fromkeys([*self.found_sitemaps, *self._robots_sitemaps]))
        report.pages.sort(key=lambda page: (page.depth, page.is_script, page.url))
        report.elapsed_seconds = time.monotonic() - started
        report.finished_at = datetime.now(UTC).isoformat()
        emit_progress(
            self.progress,
            ProgressEvent("complete", len(report.pages), len(report.pages), "Crawl complete"),
        )
        return report


def crawl_website(
    config: CrawlConfig,
    progress: ProgressCallback | None = None,
    control: JobControl | None = None,
    page_callback: Callable[[CrawlPage], None] | None = None,
) -> CrawlReport:


    return WebCrawlerService(
        config,
        progress=progress,
        control=control,
        page_callback=page_callback,
    ).run()
