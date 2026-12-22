from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

_ACTIVE_TAGS = {"script", "iframe", "object", "embed", "form"}
_URL_ATTRIBUTES = {
    "script": "src", "iframe": "src", "img": "src", "source": "src", "video": "src", "audio": "src",
    "embed": "src", "object": "data", "form": "action",
}
_MAX_SCRIPT_TEXT = 200_000


@dataclass
class Page:
    title: str = ""
    generator: str = ""
    assets: list[tuple[str, str]] = field(default_factory=list)
    attributes: set[str] = field(default_factory=set)
    scripts: str = ""

    @property
    def evidence(self) -> str:
        return "\n".join([*(link for _, link in self.assets), *sorted(self.attributes), self.scripts])

    def insecure_assets(self, base_url: str) -> tuple[list[str], list[str]]:
        active, passive = [], []
        for tag, link in self.assets:
            absolute = resolve(base_url, link)
            if urlsplit(absolute).scheme == "http":
                (active if tag in _ACTIVE_TAGS or tag == "link" else passive).append(absolute)
        return list(dict.fromkeys(active)), list(dict.fromkeys(passive))


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page = Page()
        self._inside = ""
        self._title: list[str] = []
        self._title_done = False
        self._scripts: list[str] = []
        self._script_size = 0

    def handle_starttag(self, tag, attrs):
        values = {name: value or "" for name, value in attrs}
        self._inside = tag if tag in {"title", "script"} else ""
        self.page.attributes.update(name for name in values if name.startswith(("data-", "ng-", "v-", "__")))
        if values.get("id", "").startswith("__"):
            self.page.attributes.add(values["id"])
        if tag == "meta" and values.get("name", "").casefold() == "generator" and not self.page.generator:
            self.page.generator = values.get("content", "").strip()[:200]
        if tag == "link" and {"stylesheet", "preload", "modulepreload"} & set(values.get("rel", "").casefold().split()):
            self._add(tag, values.get("href", ""))
        elif tag in _URL_ATTRIBUTES:
            self._add(tag, values.get(_URL_ATTRIBUTES[tag], ""))

    def _add(self, tag: str, link: str) -> None:
        if link.strip() and not link.startswith("data:"):
            self.page.assets.append((tag, link.strip()))

    def handle_endtag(self, tag):
        self._title_done = self._title_done or tag == "title"
        self._inside = ""

    def handle_data(self, data):
        if self._inside == "title" and not self._title_done:
            self._title.append(data)
        elif self._inside == "script" and self._script_size < _MAX_SCRIPT_TEXT:
            self._scripts.append(data)
            self._script_size += len(data)

    def finish(self) -> Page:
        self.page.title = " ".join("".join(self._title).split())[:300]
        self.page.scripts = "".join(self._scripts)[:_MAX_SCRIPT_TEXT]
        return self.page


def parse_page(markup: str) -> Page:
    collector = _Collector()
    collector.feed(markup)
    collector.close()
    return collector.finish()


def resolve(base_url: str, link: str) -> str:
    try:
        return urljoin(base_url, link)
    except ValueError:
        return ""


def decode_body(body: bytes, content_type: str) -> str:
    # I ignore the Latin-1 default of requests because it corrupts pages that declare their charset only in markup.
    declared = re.search(r"charset=[\"']?([\w-]+)", content_type, re.I)
    charset = declared.group(1) if declared else ""
    if not charset:
        in_markup = re.search(rb"<meta[^>]{0,200}charset=[\"']?([\w-]+)", body[:4096], re.I)
        charset = in_markup.group(1).decode("ascii", "ignore") if in_markup else "utf-8"
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")
