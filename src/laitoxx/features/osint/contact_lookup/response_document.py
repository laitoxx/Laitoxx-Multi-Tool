import re
from functools import cached_property


class ResponseDocument:
    def __init__(self, text):
        self.text = text

    @cached_property
    def soup(self):
        from .parsing import soup_for
        return soup_for(self.text)

    @cached_property
    def jsonld(self):
        return [node.get_text() for node in self.soup.select('script[type="application/ld+json"]')[:15]]

    @cached_property
    def github_payload(self):
        node = self.soup.select_one('script[data-target="react-app.embeddedData"]')
        return node.get_text() if node else ""

    @cached_property
    def visible(self):
        # I retain structured payloads before removing scripts from the shared tree.
        _ = self.jsonld, self.github_payload
        soup = self.soup
        scripts = " ".join(node.get_text() for node in soup.find_all("script"))
        for boundary in re.findall(r'\$RC\("B:[0-9]+","(S:[0-9]+)"\)', scripts):
            node = soup.find(id=boundary)
            if node is not None:
                node.attrs.pop("hidden", None)
        for tag in soup.select('script, style, template, noscript, nav, footer, form, [hidden], [aria-hidden="true"]'):
            tag.decompose()
        for tag in soup.select('[style]'):
            if tag.attrs is not None and re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", tag.get("style", ""), re.I):
                tag.decompose()
        return soup

    @cached_property
    def visible_text(self):
        return re.sub(r"\s+", " ", self.visible.get_text(" ", strip=True))[:150000]
