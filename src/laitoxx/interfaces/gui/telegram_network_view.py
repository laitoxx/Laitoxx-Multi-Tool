from __future__ import annotations

from laitoxx.app.telegram_network import between_people, label, names, reasons

from .domain_intelligence_view import _esc
from .telegram_common import tr

_SHOWN = 100


def say(key: str, values: dict) -> str:
    return tr(key, **values)


def _number(item: dict) -> str:
    return f"(ID {item['id']})" if item["id"] else tr(f"kind_{item['kind']}")


def _rows(view, items: list[dict], title) -> list[tuple[str, str]]:
    rows = []
    for item in items[:_SHOWN]:
        name = _esc(label(item))
        if item["username"]:
            name = f"<a href='https://t.me/{_esc(item['username'])}' style='color:{view._c('accent')}'>{name}</a>"
        text = "<br>".join(_esc(reason) for reason in reasons(item, say))
        rows.append((title(item), f"<b>{name}</b> {_esc(item['title'])} {_number(item)}<br>{text}"))
    if len(items) > _SHOWN:
        rows.append(("", _esc(tr("more_in_report", count=len(items) - _SHOWN))))
    return rows


def show_network(view, report: dict) -> str:
    known, gifts, coverage = names(report), report["gifts"], report["coverage"]
    people = report["people"]
    view._set_card("id", str(report["source"]["id"]), "")
    view._set_card("dc", "-", "")
    view._set_card("kind", tr(f"kind_{report['source']['kind']}"), "")
    view._set_card("seen", str(gifts["total"]), tr("gifts_hidden", count=gifts["hidden"]))
    view._set_card("count", str(len(people)), tr("profiles_read", count=coverage["profiles"]))
    stopped = [("", _esc(tr(f"stopped_{coverage['stopped']}")))] if coverage["stopped"] else []
    if coverage.get("profiles_limited"):
        stopped.append(("", _esc(tr("profiles_limited"))))
    if coverage.get("pages_failed"):
        stopped.append(("", _esc(tr("pages_failed", count=coverage["pages_failed"]))))
    rows = _rows(view, people, lambda item: tr(f"strength_{item['strength']}"))
    places = _rows(view, report["places"], lambda item: tr(f"kind_{item['kind']}"))
    paths = [(known.get(path["to"], ""), _esc(" > ".join(known[key] for key in path["keys"]) or tr("no_path"))) for path in report["paths"]]
    circles = [(str(len(circle)), _esc(", ".join(known[key] for key in circle))) for circle in report["circles"]]
    others = [(tr(f"link_{link['kind']}"), _esc(f"{known[link['from']]} > {known[link['to']]}" + (f" ({link['count']})" if link["count"] > 1 else "")))
              for link in between_people(report)][:_SHOWN]
    wallets = [(label(item), view._list(item["wallets"])) for item in (report["source"], *people, *report["places"]) if item["wallets"]]
    parts = [view._heading(report["source"]["title"] or label(report["source"]), tr("network_note"))]
    if stopped:
        parts.append(view._section(tr("coverage"), stopped))
    if paths:
        parts.append(view._section(tr("paths"), paths))
    parts.append(view._section(tr("people"), rows, tr("no_people")))
    parts += [view._section(title, items) for title, items in (
        (tr("network_places"), places), (tr("links_between"), others), (tr("circles"), circles), (tr("wallets"), wallets)) if items]
    return "".join(parts)
