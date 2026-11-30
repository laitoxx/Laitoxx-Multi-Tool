from collections import defaultdict

from laitoxx.shared.identifiers import ton_address

from .primitives import safe_int, stable_id


def token_counterparties(seed, transfers, labels):

    rows, seen = {}, set()
    totals = defaultdict(int)
    for transfer in transfers:
        if transfer.get("transaction_aborted") is not False:
            continue
        source = ton_address(transfer.get("source") or "")
        destination = ton_address(transfer.get("destination") or "")
        master = ton_address(transfer.get("jetton_master") or "")
        amount = safe_int(transfer.get("amount"))
        if not source or not destination or not master or source == destination or amount <= 0:
            continue
        if seed not in {source, destination}:
            continue
        key = stable_id(
            transfer.get("transaction_hash"),
            transfer.get("transaction_lt"),
            transfer.get("query_id"),
            source,
            destination,
            master,
            amount,
        )
        if key in seen:
            continue
        seen.add(key)
        direction = "out" if source == seed else "in"
        cp = destination if direction == "out" else source
        group = direction, cp, master
        row = rows.setdefault(
            group,
            {
                "address": cp,
                "direction": direction,
                "asset": master,
                "count": 0,
                "amount_raw": "0",
                "transaction_hashes": [],
                "service": labels.get(cp, {}),
                "scope": "Direct indexed jetton transfer; token authenticity and fiat conversion unverified",
            },
        )
        row["count"] += 1
        totals[group] += amount
        row["amount_raw"] = str(totals[group])
        row["transaction_hashes"].append(transfer.get("transaction_hash"))
    return sorted(rows.values(), key=lambda row: (row["asset"], row["direction"], row["address"]))
