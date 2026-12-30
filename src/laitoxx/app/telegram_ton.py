from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from copy import deepcopy

from laitoxx.features.osint.tongue.wallet_links import find_transfers

_ORDER = ("strong", "medium", "weak", "indirect")
LASTING = 3


def wallet_owners(report: dict) -> dict[str, int]:
    # I skip a wallet shown by several people: it is unclear who of them sent a transfer.
    people = [report["source"], *report["people"]]
    shown = Counter(address for item in people for address in item["wallets"])
    return {address: item["key"] for item in people for address in item["wallets"] if shown[address] == 1}


def with_transfers(report: dict, cancelled: Callable[[], bool] = lambda: False, find: Callable = find_transfers) -> dict:
    report, owners = deepcopy(report), wallet_owners(report)
    if len(set(owners.values())) < 2:
        report["ton_check"] = {"checked": 0, "partial": 0, "skipped": len(owners), "stopped": False, "found": 0}
        return report
    answer = find(list(owners), cancelled)
    # I replace links of an earlier check, so a repeated check does not count transfers twice.
    report["links"] = [link for link in report["links"] if link["kind"] != "ton"]
    totals: dict[tuple[int, int], dict] = {}
    for item in answer["transfers"]:
        pair = owners[item["from"]], owners[item["to"]]
        if pair[0] == pair[1]:
            continue
        link = totals.setdefault(pair, {"from": pair[0], "to": pair[1], "kind": "ton", "count": 0, "stars": 0, "ton": 0.0, "first": item["first"],
                                        "last": item["last"], "messages": [], "gifts": []})
        link["count"] += item["count"]
        link["ton"] = round(link["ton"] + item["ton"], 2)
        link["first"], link["last"] = min(link["first"], item["first"]), max(link["last"], item["last"])
    report["links"] += totals.values()
    root = report["source"]["key"]
    for person in report["people"]:
        both = [totals[pair] for pair in ((root, person["key"]), (person["key"], root)) if pair in totals]
        person["reasons"] = [reason for reason in person["reasons"] if reason["code"] != "ton"]
        if both:
            count, amount = sum(link["count"] for link in both), round(sum(link["ton"] for link in both), 2)
            person["reasons"].append({"code": "ton", "count": count, "amount": amount})
            person["distance"] = 1
            level = "strong" if len(both) == 2 or count >= LASTING else "medium"
            person["strength"] = min(person["strength"], level, key=_ORDER.index)
    report["ton_check"] = {"checked": len(answer["checked"]), "partial": len(answer["partial"]), "skipped": len(answer["skipped"]),
                           "stopped": answer["stopped"], "found": len({frozenset(pair) for pair in totals})}
    return report
