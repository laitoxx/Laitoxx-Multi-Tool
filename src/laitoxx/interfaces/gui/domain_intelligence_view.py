from __future__ import annotations

import html

from PyQt6.QtWidgets import QGridLayout, QLabel, QTextBrowser, QVBoxLayout, QWidget

from laitoxx.core.localization.i18n import translator
from laitoxx.core.settings.theme_palette import mix, rgb
from laitoxx.interfaces.gui.design_system import apply_stylesheet

from .design_system import resolved_theme
from .secondary_windows import MetricCard


def _t(key: str, fallback: str) -> str:
    value = translator.get(key)
    return fallback if not value or value == key else value


def _hex(color: str) -> str:
    return "#" + "".join(f"{channel:02x}" for channel in rgb(color))


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


class DomainOverview(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = resolved_theme({})
        self._report: dict | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.cards = {name: MetricCard(*card) for name, card in self._card_titles().items()}
        for index, card in enumerate(self.cards.values()):
            card.caption = QLabel("-")
            card.caption.setObjectName("Muted")
            card.caption.setWordWrap(True)
            card.layout().addWidget(card.caption)
            card.value.setText("-")
            grid.addWidget(card, 0, index)
            grid.setColumnStretch(index, 1)
        layout.addLayout(grid)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setObjectName("DomainReport")
        layout.addWidget(self.browser, 1)
        self.show_placeholder()

    def _card_titles(self) -> dict[str, tuple[str, str]]:
        return {
            "score": (_t("di_card_score", "Security score"), "shield"),
            "http": (_t("di_card_http", "HTTP"), "globe"),
            "tls": (_t("di_card_tls", "Certificate"), "check"),
            "age": (_t("di_card_age", "Domain age"), "clock"),
            "dns": (_t("di_card_dns", "DNS records"), "database"),
        }

    def _hint(self) -> str:
        return _t(
            "di_overview_hint", "Enter a domain and press Search to build a DNS, registration, HTTP and TLS profile."
        )

    def set_theme(self, theme: dict) -> None:
        self._theme = resolved_theme(theme)
        if self._report is not None:
            self.show_report(self._report)
        else:
            self.show_placeholder()

    def _set_card(self, key: str, value: str, caption: str, tone: str = "") -> None:
        card = self.cards[key]
        card.value.setText(value)
        card.caption.setText(caption)
        color = self._theme.get(f"{tone}_color") if tone else ""
        apply_stylesheet(card.value, f"color: {color};" if color else "")

    def show_placeholder(self, message: str = "") -> None:
        self._report = None
        for key in self.cards:
            self._set_card(key, "-", "")
        text = message or self._hint()
        self.browser.setHtml(self._document(f"<p style='color:{self._c('text_secondary')}'>{_esc(text)}</p>"))

    def show_loading(self, domain: str) -> None:
        self.show_placeholder(_t("di_overview_loading", "Collecting intelligence for {domain}…").replace("{domain}", domain))

    def _c(self, name: str) -> str:
        return _hex(self._theme.get(f"{name}_color", "#888888"))

    def _document(self, body: str) -> str:
        font = self._theme.get("font_family") or "Segoe UI"
        return (
            f"<html><body style=\"font-family:'{_esc(font)}'; color:{self._c('text_primary')};\">{body}</body></html>"
        )

    def _section(self, title: str, rows: list[tuple[str, str]], empty: str = "") -> str:
        accent = self._c("accent")
        surface = mix(self._theme["surface_work_color"], self._theme["text_primary_color"], 0.04)
        border = mix(self._theme["surface_work_color"], self._theme["text_primary_color"], 0.14)
        muted = self._c("text_secondary")
        body = []
        if not rows:
            body.append(f"<tr><td style='color:{muted}; padding:6px 10px;'>{_esc(empty or '-')}</td></tr>")
        for key, value in rows:
            body.append(
                f"<tr><td width='28%' style='color:{muted}; padding:5px 10px; border-bottom:1px solid {border};'>"
                f"{_esc(key)}</td><td style='padding:5px 10px; border-bottom:1px solid {border};'>{value}</td></tr>"
            )
        return (
            f"<p style='margin:14px 0 6px 0; font-size:15px; font-weight:700; color:{accent};'>{_esc(title)}</p>"
            f"<table width='100%' cellspacing='0' cellpadding='0' style='background:{surface};"
            f" border:1px solid {border};'>{''.join(body)}</table>"
        )

    def _pill(self, text: str, tone: str) -> str:
        color = self._c(tone)
        return f"<span style='color:{color}; font-weight:700;'>{_esc(text)}</span>"

    def _list(self, values) -> str:
        items = [str(value) for value in values or [] if str(value).strip()]
        if not items:
            return f"<span style='color:{self._c('text_muted')}'>-</span>"
        return "<br>".join(_esc(item) for item in items)

    def show_report(self, report: dict) -> None:
        self._report = report
        dns = report.get("dns") or {}
        registration = report.get("registration") or {}
        http = report.get("http") or {}
        tls = report.get("tls") or {}
        errors = report.get("errors") or {}
        analysis = report.get("analysis") or {"score": None, "findings": []}

        score = analysis.get("score")
        if isinstance(score, int):
            tone = "success" if score >= 80 else "warning" if score >= 55 else "danger"
            counts = {}
            for item in analysis.get("findings", []):
                counts[item["level"]] = counts.get(item["level"], 0) + 1
            caption = ", ".join(f"{value} {key}" for key, value in counts.items()) or _t("di_no_findings", "No issues")
            self._set_card("score", f"{score}/100", caption, tone)
        status = http.get("status")
        if status:
            tone = "success" if status < 300 else "warning" if status < 400 else "danger"
            self._set_card("http", str(status), http.get("server") or http.get("final_url", ""), tone)
        else:
            self._set_card("http", "-", errors.get("http", "")[:60], "danger" if "http" in errors else "")
        days_left = tls.get("days_left")
        if isinstance(days_left, int):
            tone = "success" if days_left > 30 else "warning" if days_left >= 0 else "danger"
            issuer = (tls.get("issuer") or {}).get("organizationName") or (tls.get("issuer") or {}).get("commonName", "")
            self._set_card("tls", f"{days_left} d", f"{tls.get('protocol', '')} · {issuer}", tone)
        else:
            self._set_card("tls", "-", errors.get("tls", "")[:60], "danger" if "tls" in errors else "")
        age = registration.get("age_days")
        if isinstance(age, int):
            years = age / 365.25
            label = f"{years:.1f} y" if years >= 1 else f"{age} d"
            self._set_card("age", label, registration.get("registrar", ""), "warning" if age < 90 else "")
        else:
            self._set_card("age", "-", errors.get("registration", "")[:60])
        record_count = sum(len(values) for values in dns.values())
        self._set_card("dns", str(record_count), ", ".join(sorted(dns))[:80])

        parts = [
            f"<p style='font-size:20px; font-weight:700; margin:0;'>{_esc(report.get('domain', ''))}</p>"
            f"<p style='color:{self._c('text_secondary')}; margin:2px 0 0 0;'>"
            f"{_esc(_t('di_collected_at', 'Collected'))}: {_esc(report.get('collected_at', '')[:19].replace('T', ' '))} GMT</p>"
        ]
        level_tone = {"high": "danger", "medium": "warning", "low": "accent", "info": "text_secondary"}
        finding_rows = [
            (
                item["level"].upper(),
                self._pill(item["title"], level_tone.get(item["level"], "text_secondary"))
                + (f"<br><span style='color:{self._c('text_secondary')}'>{_esc(item['detail'])}</span>" if item.get("detail") else ""),
            )
            for item in analysis.get("findings", [])
        ]
        parts.append(self._section(_t("di_findings", "Findings"), finding_rows, _t("di_no_findings", "No issues")))

        http_rows = []
        if http:
            http_rows = [
                ("Status", self._pill(str(http.get("status", "")), "success" if (http.get("status") or 500) < 400 else "danger")),
                ("Final URL", f"<a href='{_esc(http.get('final_url', ''))}' style='color:{self._c('accent')}'>{_esc(http.get('final_url', ''))}</a>"),
                ("Title", _esc(http.get("title", ""))),
                ("Server", _esc(http.get("server", ""))),
                ("X-Powered-By", _esc(http.get("powered_by", "")) or "-"),
                ("Content-Type", _esc(http.get("content_type", ""))),
                ("Redirects", self._list(http.get("redirects"))),
            ]
            headers_html = []
            for name, value in (http.get("security_headers") or {}).items():
                headers_html.append(f"{self._pill('+', 'success')} {_esc(name)}: <span style='color:{self._c('text_secondary')}'>{_esc(value[:120])}</span>")
            for name in http.get("missing_security_headers") or []:
                headers_html.append(f"{self._pill('-', 'danger')} {_esc(name)}")
            http_rows.append(("Security headers", "<br>".join(headers_html) or "-"))
        parts.append(self._section("HTTP", http_rows, errors.get("http", "")))

        tls_rows = []
        if tls:
            subject = tls.get("subject") or {}
            issuer = tls.get("issuer") or {}
            tls_rows = [
                ("Protocol", _esc(tls.get("protocol", ""))),
                ("Cipher", _esc(tls.get("cipher", ""))),
                ("Subject", _esc(subject.get("commonName", ""))),
                ("Issuer", _esc(" / ".join(str(value) for value in issuer.values()))),
                ("Valid", f"{_esc(tls.get('not_before', ''))} → {_esc(tls.get('not_after', ''))}"),
                ("Days left", _esc(tls.get("days_left", ""))),
                ("Serial", _esc(tls.get("serial", ""))),
                (f"SAN ({tls.get('san_count', 0)})", self._list(tls.get("san"))),
            ]
        parts.append(self._section("TLS", tls_rows, errors.get("tls", "")))

        dns_order = ("A", "AAAA", "CNAME", "NS", "MX", "TXT", "SOA", "CAA", "DMARC", "MTA-STS")
        dns_rows = [(kind, self._list(dns[kind])) for kind in dns_order if dns.get(kind)]
        dns_rows += [(kind, self._list(values)) for kind, values in dns.items() if kind not in dns_order]
        parts.append(self._section("DNS", dns_rows, errors.get("dns", "")))

        registration_rows = []
        if registration:
            events = registration.get("events") or {}
            registration_rows = [
                ("Registrar", _esc(registration.get("registrar", "")) or "-"),
                ("Registered", _esc(events.get("registration", "")[:10]) or "-"),
                ("Expires", _esc(events.get("expiration", "")[:10]) or "-"),
                ("Last changed", _esc(events.get("last changed", "")[:10]) or "-"),
                ("DNSSEC", self._pill("signed", "success") if registration.get("dnssec") else self._pill("unsigned", "warning")),
                ("Status", self._list(registration.get("status"))),
                ("Nameservers", self._list(registration.get("nameservers"))),
            ]
        parts.append(self._section(_t("di_registration", "Registration (RDAP)"), registration_rows, errors.get("registration", "")))
        self.browser.setHtml(self._document("".join(parts)))
