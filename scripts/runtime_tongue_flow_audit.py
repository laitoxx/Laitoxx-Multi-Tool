from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import patch

import requests

from laitoxx.features.osint.tongue.domain.flows import find_service_paths, unique_transfers
from laitoxx.features.osint.tongue.domain.models import GiftIdentity
from laitoxx.features.osint.tongue.domain.nft import score_gift_nft
from laitoxx.features.osint.tongue.domain.token_flows import token_counterparties
from laitoxx.features.osint.tongue.graph_adapter import _merge_primary_evidence, report_to_graph
from laitoxx.features.osint.tongue.persistence.evidence import EvidenceDB
from laitoxx.features.osint.tongue.provider.public_labels import CATALOG_URL, PublicLabelClient, exchange_id
from laitoxx.features.osint.tongue.provider.toncenter import OperationCancelled
from laitoxx.features.osint.tongue.reporting.graph import build_graph
from laitoxx.features.osint.tongue.scanner.wallet_analysis import WalletAnalysisMixin
from laitoxx.features.osint.tongue.service import TongueOptions, run_investigation
from laitoxx.shared.identifiers import ton_address, ton_friendly

A, B, C, D = ["0:" + character * 64 for character in "abcd"]


def movement(source, destination, time=1, **extra):
    return dict(
        source=source,
        destination=destination,
        amount_nano="1000000001",
        amount_ton=1.000000001,
        success=True,
        bounced=False,
        message_created_lt=time,
        message_hash=f"{source}:{destination}:{time}",
        **extra,
    )


def message_rules():
    scanner = WalletAnalysisMixin()
    scanner.known_labels = {}
    msg = {
        "source": ton_friendly(A),
        "destination": ton_friendly(B, bounceable=False),
        "value": "999999999999999999999",
        "created_lt": "10",
        "hash": "msg",
    }
    outgoing = scanner.parse_movements(A, [{"hash": "out", "out_msgs": [msg]}], {})
    incoming = scanner.parse_movements(B, [{"hash": "in", "in_msg": msg}], {})
    assert outgoing[0].movement_id == incoming[0].movement_id
    assert outgoing[0].amount_nano == msg["value"]
    assert outgoing[0].source == A and outgoing[0].destination == B
    combined = [asdict(row) for row in outgoing + incoming]
    assert len(unique_transfers(combined)[0]) == 1
    failed = scanner.parse_movements(B, [{"hash": "in", "in_msg": msg, "description": {"aborted": True}}], {})
    assert not unique_transfers(combined + [asdict(failed[0])])[0]
    bounced = scanner.parse_movements(A, [{"out_msgs": [{**msg, "bounced": True}]}], {})
    assert not unique_transfers([asdict(bounced[0])])[0]
    assert not scanner.parse_movements(A, [{"out_msgs": [{**msg, "source": "invalid"}]}], {})
    assert not scanner.parse_movements(A, [{"out_msgs": [{**msg, "source": None}]}], {})
    assert scanner.classify_counterparty(B, "", {B: {"domain": "binance.scammer.ton"}})[1] < 0.5
    with tempfile.TemporaryDirectory() as directory:
        db = EvidenceDB(Path(directory) / "evidence.db")
        assert db.save_movements(A, outgoing) == 1
        assert db.save_movements(B, incoming) == 1
        assert db.save_movements(A, outgoing) == 0
        payload = json.loads(db.conn.execute("SELECT payload_json FROM message_observations LIMIT 1").fetchone()[0])
        assert payload["amount_nano"] == msg["value"]
        db.close()
    print("PASS canonical addresses, exact amounts, message dedup, failed/bounced observations, evidence persistence")


def path_rules():
    labels = {C: {"label": "Binance", "exchange_id": "binance", "confidence": 0.9}}
    transfers = [movement(A, B, 10), movement(B, C, 20), movement(C, D, 2), movement(D, A, 3)]
    result = find_service_paths(A, transfers, labels)
    assert {(row["direction"], tuple(row["addresses"])) for row in result["paths"]} == {
        ("out", (A, B, C)),
        ("in", (C, D, A)),
    }
    assert all(row["confidence"] < 0.9 for row in result["paths"])
    assert not find_service_paths(A, [movement(A, B, 10), movement(B, C, 9)], labels)["paths"]
    assert not find_service_paths(A, transfers, labels, max_depth=1)["paths"]
    cycle = find_service_paths(A, transfers + [movement(B, A, 11)], labels, max_states=3)
    assert cycle["states_examined"] <= 3
    assert all(len(path["addresses"]) == len(set(path["addresses"])) for path in cycle["paths"])
    no_time = [movement(A, B, 0), movement(B, C, 0)]
    assert not find_service_paths(A, no_time, labels)["paths"]
    assert len(find_service_paths(A, [movement(A, C, 0)], labels)["paths"]) == 1
    try:
        find_service_paths(A, transfers, labels, cancelled=lambda: True)
        raise AssertionError("Cancellation ignored")
    except OperationCancelled:
        pass
    tokens = [
        {
            "source": A,
            "destination": C,
            "jetton_master": B,
            "amount": "1234567890123456789",
            "transaction_hash": "token",
            "transaction_aborted": False,
        }
    ]
    rows = token_counterparties(A, tokens * 2, labels)
    assert rows[0]["amount_raw"] == tokens[0]["amount"] and rows[0]["count"] == 1
    assert not token_counterparties(A, [{**tokens[0], "transaction_aborted": True}], labels)
    print("PASS directional/time-ordered paths, bounded expansion, cycles, unknown times, tokens and cancellation")


class Response:
    def __init__(self, data, fail=False):
        self.data, self.fail = data, fail

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        if self.fail:
            raise requests.HTTPError("HTTP 429")

    def iter_content(self, _):
        yield json.dumps(self.data).encode()


class Session:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def get(self, url, **_):
        self.calls.append(url)
        if url == CATALOG_URL:
            return Response([{"address": ton_friendly(C), "name": "Binance", "require_memo": True}], self.fail)
        if "coingecko" in url:
            return Response({"name": "Binance", "country": "Source country", "centralized": True})
        return Response({"address": url.rsplit("/", 1)[-1], "name": "unknown"})


def source_rules():
    with tempfile.TemporaryDirectory() as directory, patch("time.sleep"):
        session = Session()
        client = PublicLabelClient(Path(directory), request_budget=2, session=session)
        client.load_catalog()
        client.last_request = 0
        row = client.enrich_country(client.lookup(C))
        assert row["country"] == "Source country" and row["country_source"].startswith("https://api.coingecko")
        assert len(session.calls) == 2
        assert client.lookup(A) == {} and len(session.calls) == 2
        cached = PublicLabelClient(Path(directory), request_budget=0, session=Session(fail=True))
        cached.load_catalog()
        assert cached.labels[C]["label"] == "Binance" and not cached.session.calls
        assert exchange_id("Binance support scam") == "" and exchange_id("NotBinance") == ""
        assert exchange_id("Bitget12") == "bitget" and exchange_id("OKX 1") == "okex"
    with tempfile.TemporaryDirectory() as directory:
        failed = PublicLabelClient(Path(directory), session=Session(fail=True))
        failed.load_catalog()
        assert failed.sources[0]["status"] == "error" and not failed.labels
        failed.cancelled = lambda: True
        try:
            failed.lookup(A)
            raise AssertionError("Cancellation ignored")
        except OperationCancelled:
            pass
    print(
        "PASS public catalog schemas, country provenance, exact service aliases, cache, budgets, rate limit and cancellation"
    )


class FakeTonClient:
    def __init__(self, **_):
        self.calls = []

    def close(self):
        pass

    def v3(self, path, params):
        return {"wallets": [{"is_wallet": True}], "accounts": [{}]}

    def paginate(self, path, key, params, limit, **_):
        if path != "transactions":
            return [], {}
        address = params["account"]
        self.calls.append(address)
        if address == A:
            msg = {"source": A, "destination": B, "value": "1000000000", "created_lt": 10, "hash": "ab"}
            return [{"hash": "a", "lt": "11", "now": 1000, "out_msgs": [msg]}], {}
        if address == B:
            msg = {"source": B, "destination": C, "value": "900000000", "created_lt": 20, "hash": "bc"}
            return [{"hash": "b", "lt": "21", "now": 1010, "out_msgs": [msg]}], {}
        return [], {}


def final_export():
    with tempfile.TemporaryDirectory() as directory:
        labels = Path(directory) / "labels.json"
        labels.write_text(json.dumps({C: "Binance"}))
        options = TongueOptions(
            target=A,
            target_kind="wallet",
            recursive=False,
            public_profiles=False,
            price_estimates=False,
            public_service_labels=False,
            tx_limit=20,
            flow_wallet_budget=2,
            labels_path=str(labels),
            output_dir=directory,
        )
        with (
            patch("laitoxx.features.osint.tongue.service.TonCenterClient", FakeTonClient),
            patch("laitoxx.features.osint.tongue.service.GiftCorrelationEngine.enrich_wallet_collectibles"),
            patch("requests.sessions.Session.request", side_effect=AssertionError("Unexpected network")),
        ):
            report = run_investigation(options)
        flow = report["fund_flows"]
        assert len(flow["paths"]) == 1 and flow["paths"][0]["addresses"] == [A, B, C]
        assert len(flow["coverage"]["wallets"]) == 2
        exported = json.loads(Path(report["artifacts"]["json"]).read_text())
        assert exported["fund_flows"] == flow and exported["artifacts"] == report["artifacts"]
        html = Path(report["artifacts"]["html"]).read_text()
        assert "Binance" in html and "Possible service entry" in html
        graph = report["graph"]
        keys = [(e["source"], e["target"], e.get("kind")) for e in graph["edges"]]
        assert len(keys) == len(set(keys)), keys
        assert ton_address(report["summary"]["seed_bounceable"]) == A
        with (
            patch("laitoxx.features.osint.tongue.service.TonCenterClient", FakeTonClient),
            patch("laitoxx.features.osint.tongue.service.GiftCorrelationEngine.enrich_wallet_collectibles"),
            patch(
                "laitoxx.features.osint.tongue.service.GiftCorrelationEngine.recursive_explore",
                return_value={"graph": {"nodes": [], "edges": []}, "seed": {"type": "wallet", "id": A}},
            ),
            patch("requests.sessions.Session.request", side_effect=AssertionError("Unexpected network")),
        ):
            recursive = run_investigation(replace(options, recursive=True))
        assert len(recursive["fund_flows"]["paths"]) == 1
        exported = json.loads(Path(recursive["artifacts"]["json"]).read_text())
        assert exported == recursive
        assert "Possible service entry" in Path(recursive["artifacts"]["html"]).read_text()
    print("PASS bounded investigation pipeline, offline labels, graph dedup, complete final JSON/HTML export")


def collectible_and_asset_rules():
    gift = GiftIdentity(
        slug="plushpepe-123", source_url="https://t.me/nft/plushpepe-123", title="Plush Pepe", number=123
    )
    item = {
        "address": B,
        "owner_address": ton_friendly(A),
        "content": {"name": "Plush Pepe #123", "external_url": "https://t.me/nft/PlushPepe-123"},
    }
    match = score_gift_nft(gift, item, {}, owner_hint=A)
    assert 0.75 <= match.confidence < 0.9 and match.status != "MATCH_VERIFIED"
    conflict = {**item, "content": {"name": "Plush Pepe #124", "external_url": "https://t.me/nft/PlushPepe-124"}}
    assert score_gift_nft(gift, conflict, {}).confidence == 0
    token = {"source": A, "destination": B, "jetton_master": C, "amount": "100", "transaction_aborted": False}
    graph = build_graph(
        seed=A,
        movements=[],
        nft_items=[],
        nft_transfers=[],
        jetton_transfers=[token, {**token, "jetton_master": D}, {**token, "amount": "200"}],
        address_book={},
        known_labels={},
    )
    assert len(graph["edges"]) == 2
    assert graph["edges"][0]["details"]["amount_raw"] == "300"
    report = {"graph": {"nodes": [], "edges": []}}
    _merge_primary_evidence(report, {"graph": graph})
    assert len(report["graph"]["edges"]) == 2
    model, _, _ = report_to_graph(report)
    assert len(model.edges) == 2
    print("PASS copied/conflicting NFT metadata, independent jetton assets and graph aggregation")


if __name__ == "__main__":
    message_rules()
    path_rules()
    source_rules()
    final_export()
    collectible_and_asset_rules()
