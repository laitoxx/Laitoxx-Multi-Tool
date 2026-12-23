from __future__ import annotations

from laitoxx.core.localization.i18n import translator

from .domain_intelligence_view import DomainOverview, _esc

_TONES = {"high": "danger", "medium": "warning", "low": "accent", "info": "text_secondary"}
_RISKS = {"high": "danger", "medium": "warning", "low": "accent", "none": "success"}
_STATES = {"confirmed": "success", "claimed": "warning", "failed": "danger", "unknown": ""}
_RESULTS = {"pass": "success", "fail": "danger", "softfail": "warning"}
_SHOWN = 60


def _t(key: str, **values) -> str:
    return translator.get(key, **values)


def _when(value: str) -> str:
    return value[:19].replace("T", " ") + " UTC" if value else ""


def _person(item: dict) -> str:
    return f"{item['name']} <{item['address']}>" if item["name"] else item["address"]


class MessageView(DomainOverview):
    def _card_titles(self) -> dict[str, tuple[str, str]]:
        return {
            "risk": (_t("em_card_risk"), "shield"),
            "sender": (_t("em_card_sender"), "user-scan"),
            "route": (_t("em_card_route"), "database"),
            "links": (_t("em_card_links"), "globe"),
            "files": (_t("em_card_files"), "file-info"),
        }

    def _hint(self) -> str:
        return _t("em_hint")

    def show_report(self, report: dict) -> None:
        self._report = report
        self._fill_cards(report)
        self.browser.setHtml(self._document("".join((
            f"<p style='font-size:20px; font-weight:700; margin:0;'>{_esc(report['subject'] or _t('em_no_subject'))}</p>",
            f"<p style='color:{self._c('text_secondary')}; margin:2px 0 0 0;'>{_esc(report['file'])}</p>",
            self._section(_t("di_findings"), [self._finding(item) for item in report["findings"]], _t("di_no_findings")),
            self._letter(report),
            self._checks(report),
            self._route(report),
            self._links(report),
            self._files(report),
        ))))

    def _fill_cards(self, report: dict) -> None:
        risk, state = report["risk"], report["sender_state"]
        self._set_card("risk", _t(f"em_risk_{risk}"),
                       _t("em_risk_note") if risk == "none" else _t("sp_problems", count=self._problems(report)), _RISKS[risk])
        self._set_card("sender", _t(f"em_state_{state}"), report["sender"]["domain"], _STATES[state])
        self._set_card("route", str(len(report["route"])), _t("em_origin", ip=report["origin_ip"]) if report["origin_ip"] else "")
        for key, items in (("links", report["links"]), ("files", report["attachments"])):
            marked = sum(bool(item["flags"]) for item in items)
            self._set_card(key, str(len(items)), _t("em_suspicious", count=marked), "warning" if marked else "")

    @staticmethod
    def _problems(report: dict) -> int:
        return sum(item["severity"] != "info" for item in report["findings"])

    def _muted(self, text: str) -> str:
        return f"<span style='color:{self._c('text_secondary')}'>{_esc(text)}</span>"

    def _finding(self, item: dict) -> tuple[str, str]:
        title = translator.get(f"em_f_{item['code']}", subject=item["subject"], **item["values"])
        advice = translator.get(f"em_a_{item['code']}")
        return _t(f"sp_severity_{item['severity']}"), f"{self._pill(title, _TONES[item['severity']])}<br>{self._muted(advice)}"

    def _letter(self, report: dict) -> str:
        rows = [
            (_t("em_from"), _esc(_person(report["sender"]))),
            (_t("em_to"), self._list(map(_person, report["to"]))),
            (_t("em_copy"), self._list(map(_person, report["copy"]))),
            (_t("em_reply_to"), self._list(map(_person, report["reply_to"]))),
            (_t("em_return_path"), _esc(report["return_path"])),
            (_t("em_date"), _esc(_when(report["date"]))),
            ("Message-ID", _esc(report["message_id"])),
            (_t("em_mailer"), _esc(report["mailer"])),
            ("SHA-256", _esc(report["sha256"])),
        ]
        empty = self._list([])
        return self._section(_t("em_message"), [row for row in rows if row[1] and row[1] != empty])

    def _checks(self, report: dict) -> str:
        rows = []
        for item in report["authentication"]["results"]:
            result = self._pill(item["result"], _RESULTS.get(item["result"], "text_secondary"))
            rows.append((item["method"].upper(), f"{result} {_esc(item['domain'])}<br>{self._muted(item['detail'])}"))
        for item in report["signatures"]:
            body, state = _t(f"em_body_{item['body']}"), _t(f"em_sig_{item['signature']}")
            tone = "danger" if "changed" in item["body"] or item["signature"] == "invalid" else (
                "success" if item["signature"] == "valid" else "text_secondary")
            rows.append((_t("em_signature", domain=item["domain"]), f"{self._pill(state, tone)}, {_esc(body)}"))
        if report["dmarc_policy"]:
            key = f"em_policy_{report['dmarc_policy']}"
            text = translator.get(key)
            rows.append((_t("em_dmarc_policy"), _esc(report["dmarc_policy"] if text == key else text)))
        return self._section(_t("em_checks"), rows, _t("em_no_checks"))

    def _route(self, report: dict) -> str:
        rows = []
        for number, hop in enumerate(report["route"], 1):
            source = " ".join(filter(None, (hop["from"], f"[{hop['ip']}]" if hop["ip"] else "")))
            details = [_when(hop["time"]), hop["protocol"], _t("em_encrypted") if hop["encrypted"] else _t("em_plain")]
            if hop["delay"] is not None:
                details.insert(1, _t("em_seconds", count=f"{hop['delay']:+d}"))
            rows.append((str(number), f"{_esc(source or '-')} -&gt; {_esc(hop['by'] or '-')}<br>"
                                      f"{self._muted(', '.join(filter(None, details)))}"))
        if rows:
            rows.append((_t("sp_note"), self._muted(_t("em_route_note"))))
        return self._section(_t("em_route"), rows, _t("em_route_empty"))

    def _links(self, report: dict) -> str:
        # I show addresses as plain text, so a dangerous link cannot be opened by a stray click.
        links, rows = sorted(report["links"], key=lambda item: not item["flags"]), []
        for link in links[:_SHOWN]:
            url = self._pill(link["url"][:300], "warning") if link["flags"] else _esc(link["url"][:300])
            shown = f"<br>{self._muted(_t('em_link_hidden', text=link['text']))}" if link["text"] else ""
            rows.append((link["host"], url + shown))
        if len(links) > _SHOWN:
            rows.append((_t("sp_note"), _esc(_t("em_more", count=len(links) - _SHOWN))))
        if report["image_hosts"]:
            rows.append((_t("em_image_hosts"), self._list(report["image_hosts"][:_SHOWN])))
        return self._section(_t("em_card_links"), rows, _t("em_no_links"))

    def _files(self, report: dict) -> str:
        rows = []
        for entry in report["attachments"][:_SHOWN]:
            value = f"{_esc(entry['type'])}, {entry['size']} B<br>{self._muted('SHA-256 ' + entry['sha256'])}"
            if entry["files"]:
                value += f"<br>{_esc(_t('em_archive_files'))}: {_esc(', '.join(entry['files'][:20]))}"
            rows.append((entry["name"], value))
        return self._section(_t("em_card_files"), rows, _t("em_no_files"))
