from __future__ import annotations

import re

from .page import Page

# I match header values as well as names because several headers are shared by unrelated services.
_CDN = {
    "Cloudflare": [("cf-ray", ""), ("server", "cloudflare")],
    "Akamai": [("x-akamai-transformed", ""), ("akamai-cache-status", ""), ("server", "akamaighost")],
    "Fastly": [("x-served-by", "cache-"), ("x-fastly-request-id", "")],
    "AWS CloudFront": [("x-amz-cf-id", ""), ("via", "cloudfront")],
    "Azure CDN": [("x-azure-ref", "")],
    "BunnyCDN": [("cdn-pullzone", ""), ("server", "bunnycdn")],
    "Sucuri CDN": [("x-sucuri-cache", "")],
    "Vercel": [("x-vercel-id", "")],
    "Netlify": [("x-nf-request-id", "")],
}
_BLOCK_STATUSES = {401, 403, 405, 406, 429, 503}

WAF_SIGNATURES = {
    # I require a challenge or block page because cf-ray marks every site behind the Cloudflare CDN.
    "Cloudflare WAF": lambda h, b, c: "cf-mitigated" in h or "attention required! | cloudflare" in b,
    "Sucuri": lambda h, b, c: "x-sucuri-id" in h,
    "ModSecurity": lambda h, b, c: "mod_security" in b or "modsecurity" in b,
    "Imperva": lambda h, b, c: "x-iinfo" in h or any(name.startswith(("incap_ses", "visid_incap")) for name in c),
    "F5 BIG-IP": lambda h, b, c: any(name.startswith("bigipserver") for name in c),
    "Wordfence": lambda h, b, c: "wordfence" in b,
    "DDoS-Guard": lambda h, b, c: h.get("server", "").lower() == "ddos-guard" or "__ddg1_" in c,
    "Qrator": lambda h, b, c: h.get("server", "").lower() == "qrator",
}

_CMS = {
    "WordPress": r"/wp-content/|/wp-includes/|/wp-json",
    "Joomla": r"/components/com_|/modules/mod_|/media/system/js/|joomla-script-options",
    "Drupal": r"drupal\.settings|drupal-settings-json|/sites/default/files/|/core/misc/drupal",
    "Magento": r"mage\.cookies|/skin/frontend/|/js/mage/|data-mage-init",
    "PrestaShop": r"/modules/ps_|/modules/blockcart/|var prestashop\b",
    "OpenCart": r"/catalog/view/(?:theme|javascript)/",
    "TYPO3": r"/typo3temp/|/typo3conf/",
    "1C-Bitrix": r"/bitrix/(?:js|cache|templates|panel)/",
    "Tilda": r"static\.tildacdn\.|tildacdn\.com",
    "Shopify": r"shopify\.theme|cdn\.shopify\.com",
    "Wix": r"static\.wixstatic\.com|static\.parastorage\.com",
    "Squarespace": r"static1?\.squarespace\.com|assets\.squarespace\.com",
}
_CMS_COOKIES = {
    "WordPress": ("wordpress_", "wp-settings"),
    "Joomla": ("joomla_",),
    "Drupal": ("drupal",),
    "Magento": ("mage-",),
    "1C-Bitrix": ("bitrix_sm_",),
    "PrestaShop": ("prestashop-",),
}
_VERSION = r"(?:[-.@/]v?(\d+(?:\.\d+){1,3}))?"
# I bound the rest of the file name so a hostile page cannot make the search quadratic.
_TAIL = r"(?![a-z])[\w./-]{0,120}\."
_FRONTEND = {
    "React": rf"\breact(?:-dom)?{_VERSION}{_TAIL}js|data-reactroot|__react",
    "Vue.js": rf"/vue{_VERSION}{_TAIL}js|data-v-app|__vue_",
    "Angular": rf"/angular{_VERSION}{_TAIL}js|\bng-(?:version|app)\b",
    "jQuery": rf"/jquery{_VERSION}(?:\.slim)?(?:\.min)?\.js",
    "Bootstrap": rf"/bootstrap{_VERSION}{_TAIL}(?:js|css)",
    "Next.js": r"/_next/static|__next_data__",
    "Nuxt.js": r"/_nuxt/|__nuxt",
    "Ember.js": rf"/ember{_VERSION}{_TAIL}js",
    "Svelte": r"data-sveltekit|__sveltekit",
    "Google Tag Manager": r"googletagmanager\.com",
    "Yandex Metrica": r"mc\.yandex\.(?:ru|com)",
}


def _item(name: str, category: str, evidence: str, version: str = "") -> dict:
    return {"name": name, "category": category, "version": version, "evidence": evidence}


def _split_product(value: str) -> tuple[str, str]:
    match = re.match(r"([^/\s(]+)/v?(\d[\w.-]*)", value)
    return (match.group(1), match.group(2)) if match else (value[:80], "")


def detect_technologies(headers: dict, cookies: list[str], page: Page, markup: str, status: int) -> list[dict]:
    found: dict[str, dict] = {}

    def add(item: dict) -> None:
        # I ignore letter case because the Server header often repeats a CDN or firewall name in lower case.
        key = item["name"].casefold()
        current = found.get(key)
        if current is None:
            found[key] = item
            return
        version = current["version"] or item["version"]
        if current["category"] == "server" and item["category"] != "server":
            current.update(item)
        current["version"] = version

    for header, category in (("server", "server"), ("x-powered-by", "platform"), ("x-generator", "platform")):
        if value := headers.get(header, "").strip():
            name, version = _split_product(value)
            add(_item(name, category, header, version))
    if version := headers.get("x-aspnet-version", "").strip():
        add(_item("ASP.NET", "platform", "x-aspnet-version", version))
    for name, signatures in _CDN.items():
        for header, value in signatures:
            if header in headers and value in headers[header].casefold():
                add(_item(name, "cdn", header))
                break
    # I read the body for firewall names only on refusals because ordinary articles mention these products too.
    refusal = markup[:100_000].casefold() if status in _BLOCK_STATUSES else ""
    for name, matches in WAF_SIGNATURES.items():
        if matches(headers, refusal, cookies):
            add(_item(name, "waf", "response"))
    if page.generator:
        name, version = _generator(page.generator)
        add(_item(name, "cms", "meta generator", version))
    evidence = page.evidence
    for name, pattern in _CMS.items():
        if re.search(pattern, evidence, re.I):
            add(_item(name, "cms", "markup"))
        elif any(cookie.startswith(_CMS_COOKIES.get(name, ())) for cookie in cookies):
            add(_item(name, "cms", "cookie"))
    for name, pattern in _FRONTEND.items():
        if match := re.search(pattern, evidence, re.I):
            add(_item(name, "frontend", "markup", (match.group(1) or "") if match.re.groups else ""))
    return list(found.values())


def _generator(value: str) -> tuple[str, str]:
    for name in _CMS:
        if value.casefold().startswith(name.casefold()):
            match = re.match(r"[\s!]*v?(\d+(?:\.\d+)*)", value[len(name):])
            return name, match.group(1) if match else ""
    return value[:80], ""
