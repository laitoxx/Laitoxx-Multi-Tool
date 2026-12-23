from __future__ import annotations

from laitoxx.core.localization.i18n import translator
from laitoxx.features.web_audit.site_passport.findings import SECURITY_HEADERS

from .domain_intelligence_view import DomainOverview, _esc

_TONES = {"critical": "danger", "high": "danger", "medium": "warning", "low": "accent", "info": "text_secondary"}
_FACTS = {"status", "address", "certificate"}


def _t(key: str, **values) -> str:
    return translator.get(key, **values)


def _when(value: str) -> str:
    return value[:16].replace("T", " ") + " UTC"


def finding_text(item: dict) -> tuple[str, str]:
    values = {"subject": item.get("subject", ""), **item.get("values", {})}
    return translator.get(f"sp_f_{item['code']}", **values), translator.get(f"sp_a_{item['code']}")


class PassportView(DomainOverview):
    def _card_titles(self) -> dict[str, tuple[str, str]]:
        return {
            "score": (_t("di_card_score"), "shield"),
            "changes": (_t("sp_card_changes"), "refresh"),
            "http": (_t("di_card_http"), "globe"),
            "tls": (_t("di_card_tls"), "check"),
            "stack": (_t("wc_technologies"), "layers"),
        }

    def _hint(self) -> str:
        return _t("sp_hint")

    def show_report(self, report: dict) -> None:
        self._report = report
        self._fill_cards(report)
        parts = [
            f"<p style='font-size:20px; font-weight:700; margin:0;'>{_esc(report['url'])}</p>"
            f"<p style='color:{self._c('text_secondary')}; margin:2px 0 0 0;'>{_esc(_when(report['collected_at']))}</p>",
            self._comparison(report.get("comparison")),
            self._section(_t("di_findings"), [self._finding(item) for item in report["findings"]], _t("di_no_findings")),
            self._technologies(report),
            self._response(report),
            self._certificate(report),
            self._public(report),
        ]
        if report["errors"]:
            rows = [(_t(f"sp_area_{name}"), _esc(message)) for name, message in report["errors"].items()]
            parts.append(self._section(_t("sp_incomplete"), rows))
        if len(report["history"]) > 1:
            rows = [(_when(run["collected_at"]), f"{run['score']}/100 ({_esc(run['grade'])})") for run in reversed(report["history"])]
            parts.append(self._section(_t("sp_history"), rows))
        self.browser.setHtml(self._document("".join(parts)))

    def _fill_cards(self, report: dict) -> None:
        score, comparison = report["score"], report.get("comparison")
        tone = "success" if score >= 75 else "warning" if score >= 40 else "danger"
        self._set_card("score", f"{report['grade']} · {score}", _t("sp_problems", count=self._problems(report)), tone)
        if comparison:
            change = comparison["score_change"]
            tone = "success" if change > 0 else "danger" if change < 0 else ""
            counts = _t("sp_change_counts", added=len(comparison["added"]), resolved=len(comparison["resolved"]))
            self._set_card("changes", f"{change:+d}" if change else "0", counts, tone)
        else:
            self._set_card("changes", "-", _t("sp_first_check"))
        response, tls = report["response"], report["tls"]
        status = response.get("status")
        tone = "" if not status else "success" if status < 300 else "warning" if status < 400 else "danger"
        self._set_card("http", str(status or "-"), _t("sp_ms", count=response["elapsed_ms"]) if response else "", tone)
        days = tls.get("days_left")
        if report["untrusted_certificate"]:
            self._set_card("tls", "!", _t("sp_f_tls_untrusted"), "danger")
        elif isinstance(days, int):
            tone = "success" if days >= 21 else "warning" if days >= 7 else "danger"
            self._set_card("tls", _t("sp_days", count=days), tls.get("protocol") or "", tone)
        else:
            self._set_card("tls", "-", "")
        names = [item["name"] for item in report["technologies"]]
        self._set_card("stack", str(len(names)), ", ".join(names)[:80])

    @staticmethod
    def _problems(report: dict) -> int:
        return sum(item["severity"] != "info" for item in report["findings"])

    def _finding(self, item: dict) -> tuple[str, str]:
        title, advice = finding_text(item)
        return (
            _t(f"sp_severity_{item['severity']}"),
            f"{self._pill(title, _TONES[item['severity']])}<br>"
            f"<span style='color:{self._c('text_secondary')}'>{_esc(advice)}</span>",
        )

    def _comparison(self, comparison: dict | None) -> str:
        if not comparison:
            return ""
        rows = [(_t("sp_previous"), f"{_esc(_when(comparison['previous_at']))}, {comparison['previous_score']}/100")]
        rows += [(_t("sp_new"), self._pill(finding_text(item)[0], "danger")) for item in comparison["added"]]
        rows += [(_t("sp_resolved"), self._pill(finding_text(item)[0], "success")) for item in comparison["resolved"]]
        for change in comparison["changes"]:
            name = change["what"]
            label = _t(f"sp_fact_{name}") if name in _FACTS else name
            before, after = (_t("sp_present") if value == "+" else value or _t("sp_absent") for value in
                             (change["before"], change["after"]))
            rows.append((label, f"{_esc(before)} -&gt; {_esc(after)}"))
        if len(rows) == 1:
            rows.append((_t("sp_card_changes"), _esc(_t("sp_no_changes"))))
        if not comparison["same_checks"]:
            rows.append((_t("sp_note"), _esc(_t("sp_partial_comparison"))))
        return self._section(_t("sp_comparison"), rows)

    def _technologies(self, report: dict) -> str:
        groups: dict[str, list[str]] = {}
        for item in report["technologies"]:
            groups.setdefault(item["category"], []).append(f"{item['name']} {item['version']}".strip())
        rows = [(_t(f"sp_category_{name}"), self._list(values)) for name, values in groups.items()]
        return self._section(_t("wc_technologies"), rows, _t("sp_no_technologies"))

    def _response(self, report: dict) -> str:
        response = report["response"]
        if not response:
            return ""
        headers = response["headers"]
        address = _esc(response["final_url"])
        cookies = []
        for cookie in report["cookies"]:
            flags = [name for name, present in (("Secure", cookie["secure"]), ("HttpOnly", cookie["http_only"])) if present]
            if cookie["same_site"]:
                flags.append(f"SameSite={cookie['same_site']}")
            cookies.append(f"{cookie['name']}: {', '.join(flags) or '-'}")
        protection = [f"{name}: {headers[name][:160]}" for name in SECURITY_HEADERS if name in headers]
        other = [f"{name}: {value[:160]}" for name, value in headers.items() if name not in SECURITY_HEADERS]
        rows = [
            (_t("sp_fact_status"), _esc(f"{response['status']} {response['reason']}")),
            (_t("sp_fact_address"), f"<a href='{address}' style='color:{self._c('accent')}'>{address}</a>"),
            (_t("sp_title"), _esc(response["title"]) or "-"),
            (_t("sp_redirects"), self._list(f"{hop['status']} {hop['url']}" for hop in response["redirects"])),
            (_t("sp_protection"), self._list(protection)),
            ("Cookie", self._list(cookies)),
            (_t("sp_headers"), self._list(other)),
        ]
        return self._section(_t("di_card_http"), rows)

    def _certificate(self, report: dict) -> str:
        tls = report["tls"]
        if not tls:
            return ""
        issuer = " / ".join(str(value) for value in (tls.get("issuer") or {}).values())
        rows = [
            (_t("sp_tls_protocol"), _esc(f"{tls.get('protocol') or ''}, {tls.get('cipher') or ''}")),
            (_t("sp_tls_issuer"), _esc(issuer)),
            (_t("sp_tls_until"), _esc(tls.get("not_after"))),
            (_t("sp_tls_names"), self._list((tls.get("san") or [])[:20])),
        ]
        return self._section(_t("di_card_tls"), rows)

    def _public(self, report: dict) -> str:
        files = report["public_files"]
        if not files:
            return ""
        rows = [
            ("robots.txt", self._list(files["disallowed"]) if files["disallowed"] else self._presence(files["robots"])),
            ("security.txt", self._list(files["security_contacts"]) if files["security_txt"] else self._presence(False)),
            ("sitemap", _esc(_t("sp_sitemap_urls", count=files["sitemap_urls"])) if files["sitemap"] else self._presence(False)),
        ]
        return self._section(_t("sp_public"), rows)

    def _presence(self, present: bool) -> str:
        return _esc(_t("sp_present") if present else _t("sp_absent"))
