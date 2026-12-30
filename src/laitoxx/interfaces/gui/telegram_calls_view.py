from __future__ import annotations

from laitoxx.interfaces.gui.domain_intelligence_view import _esc
from laitoxx.interfaces.gui.telegram_common import tr


def versions_range(item: dict) -> str:
    if not item["first"]:
        return ""
    return tr("call_range", first=item["first"], last=item["last"]) if item["last"] else tr("call_since", first=item["first"])


def client_names(call: dict) -> list[str]:
    return [f"{tr('client_' + item['client'])} {versions_range(item)}".strip() for item in call["clients"]] or [tr("client_unknown")]


def _name(caller: dict) -> str:
    name = f"@{caller['username']}" if caller["username"] else ""
    return " ".join(filter(None, (caller["title"], name))) or f"ID {caller['id']}"


def show_calls(view, report: dict) -> str:
    calls = report["calls"]
    latest = calls[-1] if calls else None
    view._set_card("id", str(latest["caller"]["id"]) if latest else "-", "")
    view._set_card("dc", "-", "")
    view._set_card("kind", tr("kind_user") if latest else "-", "")
    view._set_card("seen", f"{latest['date'][11:19]} UTC" if latest else "-", latest["date"][:10] if latest else "")
    view._set_card("count", str(len(calls)), tr("calls"))
    parts = [view._heading(tr("calls"), tr("calls_note"))]
    if report["stopped"] == "network":
        parts.append(view._section(tr("call_interrupted"), [("", _esc(tr("stopped_network")))]))
    for call in reversed(calls):
        rows = [(tr("call_client"), "<br>".join(_esc(name) for name in client_names(call))), (tr("call_match"), _esc(tr(f"match_{call['match']}"))),
                (tr("call_time"), f"{call['date'][:10]} {call['date'][11:19]} UTC"), ("ID", str(call["caller"]["id"])),
                (tr("call_video"), _esc(tr("yes" if call["video"] else "no"))), (tr("call_versions"), _esc(", ".join(call["versions"]) or "-"))]
        parts.append(view._section(_name(call["caller"]), rows))
    if calls:
        parts.append(view._section(tr("call_accuracy"), [("", _esc(tr("call_warning")))]))
    else:
        parts.append(view._section(tr("calls"), [], tr("no_calls")))
    return "".join(parts)
