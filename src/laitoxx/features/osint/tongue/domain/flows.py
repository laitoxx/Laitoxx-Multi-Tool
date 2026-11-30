from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime
from decimal import Decimal, InvalidOperation

from laitoxx.shared.identifiers import ton_address

from .primitives import safe_int, stable_id


def _amount(row):
    try:
        value = (
            Decimal(str(row["amount_nano"]))
            if row.get("amount_nano") not in (None, "")
            else Decimal(str(row.get("amount_ton", 0))) * 1_000_000_000
        )
        return int(value) if value.is_finite() else 0
    except (InvalidOperation, ValueError, OverflowError):
        return 0


def unique_transfers(movements):
    unique, excluded = {}, 0
    rejected = set()
    for row in movements:
        source, destination = ton_address(row.get("source") or ""), ton_address(row.get("destination") or "")
        amount = _amount(row)
        if not source or not destination or source == destination or amount <= 0:
            excluded += 1
            continue
        key = (
            stable_id("message", row["message_hash"])
            if row.get("message_hash")
            else row.get("movement_id")
            or stable_id(
                source, destination, row.get("message_created_lt"), row.get("created_at"), amount, row.get("tx_hash")
            )
        )
        if row.get("success") is not True or row.get("bounced"):
            rejected.add(key)
            excluded += 1
            continue
        candidate = {**row, "source": source, "destination": destination, "amount_nano": str(amount), "id": key}
        if key in unique and (unique[key]["source"], unique[key]["destination"], unique[key]["amount_nano"]) != (
            source,
            destination,
            str(amount),
        ):
            rejected.add(key)
        else:
            unique[key] = candidate
    return [row for key, row in unique.items() if key not in rejected], excluded + len(rejected)


def _ordered(previous, current, direction):
    left, right = safe_int(previous.get("message_created_lt")), safe_int(current.get("message_created_lt"))
    if left and right:
        return right > left if direction == "out" else right < left
    try:
        left = datetime.fromisoformat(previous.get("created_at") or "")
        right = datetime.fromisoformat(current.get("created_at") or "")
        return right > left if direction == "out" else right < left
    except (TypeError, ValueError):
        return False


def find_service_paths(seed, movements, labels, *, max_depth=3, max_paths=500, max_states=4000, cancelled=None):
    seed = ton_address(seed)
    transfers, excluded = unique_transfers(movements)
    outgoing, incoming = defaultdict(list), defaultdict(list)
    direct = {}
    for row in transfers:
        outgoing[row["source"]].append(row)
        incoming[row["destination"]].append(row)
        if seed == row["source"] or seed == row["destination"]:
            direction = "out" if seed == row["source"] else "in"
            address = row["destination"] if direction == "out" else row["source"]
            key = direction, address
            record = direct.setdefault(
                key,
                {
                    "address": address,
                    "direction": direction,
                    "count": 0,
                    "amount_nano": "0",
                    "service": labels.get(address, {}),
                },
            )
            record["count"] += 1
            record["amount_nano"] = str(int(record["amount_nano"]) + int(row["amount_nano"]))
    for rows in (*outgoing.values(), *incoming.values()):
        rows.sort(key=lambda r: (-int(r["amount_nano"]), str(r.get("created_at") or ""), r["id"]))
    queue = deque([(seed, "out", [seed], []), (seed, "in", [seed], [])])
    paths, states = [], 0
    depth = max(1, min(6, max_depth))
    while queue and states < max_states and len(paths) < max_paths:
        if cancelled and cancelled():
            from ..provider.toncenter import OperationCancelled

            raise OperationCancelled("TONgue investigation cancelled")
        address, direction, visited, trail = queue.popleft()
        states += 1
        adjacency = outgoing if direction == "out" else incoming
        for row in adjacency.get(address, []):
            endpoint = row["destination"] if direction == "out" else row["source"]
            if endpoint in visited or (trail and not _ordered(trail[-1], row, direction)):
                continue
            path, addresses = trail + [row], visited + [endpoint]
            service = labels.get(endpoint, {})
            if service.get("exchange_id") or service.get("service_type") in {"exchange", "fiat_gateway"}:
                ordered = path if direction == "out" else list(reversed(path))
                paths.append(
                    {
                        "direction": direction,
                        "endpoint": endpoint,
                        "service": service,
                        "kind": "possible_exit" if direction == "out" else "possible_entry",
                        "hops": len(path),
                        "addresses": addresses if direction == "out" else addresses[::-1],
                        "transfers": ordered,
                        "confidence": round(
                            min(0.9, float(service.get("confidence", 0.5))) * 0.7 ** (len(path) - 1), 3
                        ),
                        "evidence": "Observed direct transfer" if len(path) == 1 else "Time-ordered transfer path",
                        "limitation": "Does not establish common control, flow of the same funds, or fiat conversion.",
                    }
                )
                if len(paths) >= max_paths:
                    break
            elif len(path) < depth and len(queue) + states < max_states:
                queue.append((endpoint, direction, addresses, path))
    return {
        "paths": paths,
        "direct_counterparties": sorted(direct.values(), key=lambda r: -int(r["amount_nano"])),
        "transfers": transfers,
        "excluded_observations": excluded,
        "states_examined": states,
        "path_limit_reached": bool(queue) or len(paths) >= max_paths or states >= max_states,
        "scope": "Native TON only; jetton swaps and cross-chain transfers are not traced as TON.",
        "interpretation": "Service candidates and address paths, not identity or fiat conversion proof.",
    }
