from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict
from decimal import Decimal

from laitoxx.shared.identifiers import ton_address

from .domain.flows import find_service_paths, unique_transfers
from .domain.token_flows import token_counterparties
from .provider.public_labels import PublicLabelClient, exchange_id
from .provider.toncenter import TonCenterError


def _seed(report):
    primary = report.get("primary_investigation") or report
    summary = primary.get("summary") or {}
    value = summary.get("seed_raw")
    if not value:
        summary = (primary.get("nft_report") or {}).get("summary") or summary
        value = summary.get("current_owner")
    return ton_address(value or ""), primary


def investigate_flows(report, scanner, options, cancelled, progress):
    seed, primary = _seed(report)
    if not seed:
        report["fund_flows"] = {
            "status": "no_resolved_wallet",
            "paths": [],
            "direct_counterparties": [],
            "coverage": {"detail": "No on-chain wallet resolved for this target"},
        }
        return
    progress("Tracing directional TON transfers and checking public service labels...")
    labels_client = PublicLabelClient(
        scanner.output_dir / "public_label_cache", cancelled, request_budget=options.label_request_budget
    )
    labels = {}
    if options.public_service_labels:
        labels_client.load_catalog()
        labels.update(labels_client.labels)
    for address, known in scanner.known_labels.items():
        canonical = ton_address(address)
        if not canonical:
            continue
        row = known if isinstance(known, dict) else {"label": str(known)}
        name = str(row.get("label") or row.get("name") or "")
        local = {
            "address": canonical,
            "label": name,
            "confidence": 0.6,
            "source": "investigator local labels",
            "exchange_id": exchange_id(name),
            "service_type": row.get("service_type"),
            "country": None,
        }
        labels.setdefault(canonical, local)
    tokens = token_counterparties(seed, primary.get("jetton_transfers") or [], labels)
    movements = list(primary.get("movements") or [])
    queue = deque([(seed, 0)])
    visited, queued, coverage, errors = set(), {seed}, [], []
    budget = max(1, min(30, options.flow_wallet_budget))
    depth_limit = max(1, min(6, options.flow_depth))
    per_wallet = max(1, min(500, options.tx_limit))
    minimum = max(0, int(Decimal(str(options.flow_min_ton)) * 1_000_000_000))
    remote_lookups, omitted = 0, 0
    while queue and len(visited) < budget:
        labels_client.check()
        wallet, depth = queue.popleft()
        if wallet in visited:
            continue
        visited.add(wallet)
        if wallet == seed and primary.get("movements") is not None:
            rows = list(primary.get("movements") or [])
            loaded = (primary.get("summary") or {}).get("transactions_loaded", 0)
            truncated = (primary.get("summary") or {}).get("history_truncated", False)
        else:
            progress(f"Loading flow wallet {len(visited)}/{budget}: {wallet[:16]}...")
            try:
                txs, context = scanner.client.paginate(
                    "transactions", "transactions", {"account": wallet, "sort": "desc"}, per_wallet
                )
                parsed = scanner.parse_movements(wallet, txs, context.get("address_book") or {})
                rows = [asdict(row) for row in parsed]
                scanner.db.save_movements(wallet, parsed)
                movements.extend(rows)
                loaded, truncated = len(txs), len(txs) >= per_wallet
            except TonCenterError as error:
                errors.append({"address": wallet, "error": str(error)[:250]})
                continue
        coverage.append(
            {"address": wallet, "depth": depth, "transactions_loaded": loaded, "history_may_be_truncated": truncated}
        )
        amounts = defaultdict(int)
        valid, _ = unique_transfers(rows)
        for row in valid:
            cp = row["destination"] if row["source"] == wallet else row["source"]
            if cp != wallet:
                amounts[cp] += int(row["amount_nano"])
        for cp, amount in sorted(amounts.items(), key=lambda item: (-item[1], item[0])):
            labels_client.check()
            if (
                cp not in labels
                and options.public_service_labels
                and remote_lookups < max(0, options.label_request_budget - 9)
            ):
                row = labels_client.lookup(cp)
                remote_lookups += 1
                if row:
                    labels[cp] = row
            service = labels.get(cp) or {}
            if service.get("exchange_id") or service.get("service_type") in {"exchange", "fiat_gateway"}:
                continue
            if cp in queued or depth + 1 >= depth_limit:
                continue
            if amount >= minimum and len(queued) < budget:
                queued.add(cp)
                queue.append((cp, depth + 1))
            else:
                omitted += 1
    result = find_service_paths(seed, movements, labels, max_depth=depth_limit, cancelled=cancelled)
    for row in tokens:
        cp = row["address"]
        if (
            cp not in labels
            and options.public_service_labels
            and remote_lookups < max(0, options.label_request_budget - 9)
        ):
            labels[cp] = labels_client.lookup(cp)
            remote_lookups += 1
        row["service"] = labels.get(cp, {})
    result["token_counterparties"] = tokens
    endpoints = {p["endpoint"] for p in result["paths"]}
    endpoints.update(row["address"] for row in tokens if row["service"].get("exchange_id"))
    if options.public_service_labels:
        for endpoint in sorted(endpoints):
            labels_client.enrich_country(labels[endpoint])
    result.update(
        status="complete_with_limits",
        seed=seed,
        sources=labels_client.sources,
        coverage={
            "wallets": coverage,
            "errors": errors,
            "wallet_budget": budget,
            "depth": depth_limit,
            "min_expansion_ton": str(options.flow_min_ton),
            "omitted_expansion_candidates": omitted,
            "pending_wallets": len(queue),
            "labels_enabled": options.public_service_labels,
            "scope": "Bounded recent history; missing paths or labels do not prove absence.",
        },
    )
    report["fund_flows"] = result
    report.setdefault("summary", {}).update(
        service_paths=len(result["paths"]), flow_wallets=len(visited), flow_seed=seed
    )
    _attach_flow_graph(report, result, labels)


def _attach_flow_graph(report, result, labels):
    graph = report.setdefault("graph", {"nodes": [], "edges": []})
    nodes, edges = graph.setdefault("nodes", []), graph.setdefault("edges", [])
    existing = {n["id"]: n for n in nodes}


    def node_id(address):
        return address if address in existing else f"wallet:{address}"

    for row in result["transfers"]:
        for address in (row["source"], row["destination"]):
            key = node_id(address)
            if key not in existing:
                node = {
                    "id": key,
                    "type": "wallet",
                    "label": address[:12] + "...",
                    "details": {"canonical_address": address},
                }
                nodes.append(node)
                existing[key] = node
            if labels.get(address):
                if not isinstance(existing[key].get("details"), dict):
                    existing[key]["details"] = {}
                existing[key]["details"]["service_attribution"] = labels[address]
                if address != result["seed"] and labels[address].get("label"):
                    existing[key]["label"] = labels[address]["label"]
    aggregates = {}
    for row in result["transfers"]:
        key = node_id(row["source"]), node_id(row["destination"])
        aggregate = aggregates.setdefault(key, {"count": 0, "amount_nano": 0})
        aggregate["count"] += 1
        aggregate["amount_nano"] += int(row["amount_nano"])
    # I replace aggregate transfers so primary observations are not counted twice.
    edges[:] = [
        edge
        for edge in edges
        if (edge.get("source"), edge.get("target")) not in aggregates
        or (edge.get("kind") or edge.get("relation")) != "TON_TRANSFER"
    ]
    for (source, target), data in aggregates.items():
        edges.append(
            {
                "source": source,
                "target": target,
                "kind": "TON_TRANSFER",
                "relation": "TON_TRANSFER",
                "label": "TON",
                "count": data["count"],
                "total_ton": data["amount_nano"] / 1e9,
                "confidence": 1.0,
                "details": {
                    "amount_nano": str(data["amount_nano"]),
                    "meaning": "Observed messages; sender execution does not prove recipient execution",
                },
            }
        )
