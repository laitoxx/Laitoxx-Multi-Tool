from __future__ import annotations

from laitoxx.core.localization.i18n import translator

from .domain_intelligence_view import DomainOverview, _esc
from .telegram_calls_view import show_calls
from .telegram_common import tr
from .telegram_network_view import show_network
from .telegram_photos_view import show_photos

_SHOWN = 200


def _when(value: str) -> str:
    return value[:19].replace("T", " ") + " UTC" if value else ""


class TelegramView(DomainOverview):
    def _card_titles(self) -> dict[str, tuple[str, str]]:
        return {"id": ("ID", "id-card"), "dc": (tr("dc"), "database"), "kind": (tr("kind"), "user-scan"),
                "seen": (tr("activity"), "clock"), "count": (tr("count"), "message")}

    def _hint(self) -> str:
        return tr("hint")

    def show_report(self, report: dict) -> None:
        self._report = report
        kinds = (("messages", self._messages), ("people", lambda data: show_network(self, data)),
                 ("photo_summary", lambda data: show_photos(self, data)), ("calls", lambda data: show_calls(self, data)))
        body = next((build for key, build in kinds if key in report), self._profile)(report)
        self.browser.setHtml(self._document(body))

    def _heading(self, title: str, note: str) -> str:
        return (f"<p style='font-size:20px; font-weight:700; margin:0;'>{_esc(title or '-')}</p>"
                f"<p style='color:{self._c('text_secondary')}; margin:2px 0 0 0;'>{_esc(note)}</p>")

    def _value(self, key: str, value) -> str:
        if key == "last_seen":
            return _esc(tr(f"seen_{value}"))
        if isinstance(value, bool):
            return _esc(tr("yes" if value else "no"))
        if isinstance(value, list):
            return self._list(value)
        text = str(value)
        return _esc(_when(text) if key.endswith(("_at", "_changed", "created")) else text)

    def _profile(self, report: dict) -> str:
        details = report["details"]
        self._set_card("id", str(report["id"] or "-"), "")
        self._set_card("dc", f"DC{report['dc']}" if report["dc"] else "-", tr("dc_note" if report["dc"] else "dc_unknown"))
        self._set_card("kind", tr(f"kind_{report['kind']}"), ", ".join(tr(f"flag_{flag}") for flag in report["flags"]),
                       "danger" if {"scam", "fake"} & set(report["flags"]) else "")
        seen = details.get("last_seen")
        self._set_card("seen", tr(f"seen_{seen}") if seen else "-", _when(details.get("last_seen_at", "")))
        self._set_card("count", str(details.get("members") or "-"), tr("d_members"))
        general = [(tr("usernames"), self._list(f"@{name}" for name in report["usernames"])),
                   (tr("about"), _esc(report["about"]).replace("\n", "<br>") or "-")]
        rows = [(tr(f"d_{key}"), self._value(key, value)) for key, value in details.items() if value not in (None, "", [])]
        photos = [(_when(item["date"]), _esc(f"DC{item['dc']}" + (f", {tr('video')}" if item["video"] else ""))) for item in report["photos"]]
        linked = [(tr(f"kind_{item['kind']}"), _esc(f"{item['title']} {'@' + item['username'] if item['username'] else ''} (ID {item['id']})"))
                  for item in report["linked"]]
        parts = [self._heading(report["title"], report["link"]), self._section(tr("general"), general), self._section(tr("details"), rows)]
        parts += [self._section(title, items) for title, items in ((tr("photos"), photos), (tr("linked"), linked)) if items]
        return "".join(parts)

    def _messages(self, report: dict) -> str:
        chat, rows = report["chat"], report["messages"]
        self._set_card("id", str(chat["id"]), "")
        self._set_card("dc", "-", "")
        self._set_card("kind", tr(f"kind_{chat['kind']}"), "")
        self._set_card("seen", "-", "")
        self._set_card("count", str(len(rows)), tr("authors_count", count=len(report["authors"])))
        authors = [(str(item["messages"]), _esc(f"{item['title']} {'@' + item['username'] if item['username'] else ''} (ID {item['id']})"))
                   for item in report["authors"]]
        hours = ", ".join(f"{hour:02d}: {count}" for hour, count in enumerate(report["hours_utc"]) if count)
        found = []
        for item in rows[:_SHOWN]:
            text = _esc(item["text"]).replace("\n", "<br>") or f"[{_esc(item['media'])}]"
            sender = _esc(item["sender"]["title"]) if item["sender"] else ""
            source = f"<br>{_esc(tr('forwarded', name=item['forwarded_from']))}" if item["forwarded_from"] else ""
            link = f"<br><a href='{_esc(item['link'])}' style='color:{self._c('accent')}'>{_esc(item['link'])}</a>"
            found.append((_when(item["date"]), f"<b>{sender}</b><br>{text}{source}{link}"))
        if len(rows) > _SHOWN:
            found.append(("", _esc(translator.get("em_more", count=len(rows) - _SHOWN))))
        return "".join((self._heading(chat["title"], f"@{chat['username']}"), self._section(tr("authors"), authors),
                        self._section(tr("hours"), [("UTC", _esc(hours))] if hours else []),
                        self._section(tr("messages"), found, tr("no_messages"))))
