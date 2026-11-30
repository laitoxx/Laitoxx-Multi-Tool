from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from laitoxx.shared.identifiers import ton_address

from ..domain.models import Movement
from ..domain.primitives import extract_comment, is_numeric_memo, safe_int, stable_id, ts_to_iso, tx_succeeded


class WalletAnalysisMixin:
    def classify_counterparty(self, address, comment, address_book):
        known = self.known_labels.get(address)
        if isinstance(known, str):
            return known, 0.6, ["Investigator supplied label; not independently verified"]
        if isinstance(known, Mapping):
            try:
                confidence = min(0.95, max(0, float(known.get("confidence", 0.6))))
            except (ValueError, TypeError):
                confidence = 0.6
            evidence = known.get("evidence") or ["Investigator supplied label"]
            return (
                str(known.get("label") or known.get("name") or "local label"),
                confidence,
                [str(v) for v in (evidence if isinstance(evidence, list) else [evidence])],
            )
        info = address_book.get(address) or {}

        names = [str(info.get(k) or "") for k in ("name", "label")] if isinstance(info, Mapping) else []
        if any(re.search(r"\b(exchange|custodial)\b", name, re.I) for name in names):
            return "public service label candidate", 0.5, ["TON Center named label: " + "; ".join(names)]
        if is_numeric_memo(comment):
            return "possible memo-based deposit", 0.25, ["Numeric memo; not sufficient to identify a service"]
        return "unclassified counterparty", 0.1, []

    def parse_movements(
        self, seed: str, transactions: Iterable[dict[str, Any]], address_book: Mapping[str, Any]
    ) -> list[Movement]:
        seed = ton_address(seed)
        if not seed:
            return []
        book = {ton_address(k): v for k, v in address_book.items() if ton_address(k)}
        movements, seen = [], set()
        for tx in transactions:
            tx_hash, tx_lt = str(tx.get("hash") or ""), safe_int(tx.get("lt"))
            success = tx_succeeded(tx)
            messages = [("in", tx.get("in_msg"))]
            messages.extend(("out", msg) for msg in (tx.get("out_msgs") or []))
            for direction, msg in messages:
                if not isinstance(msg, Mapping):
                    continue
                source, destination = ton_address(msg.get("source") or ""), ton_address(msg.get("destination") or "")
                if not source or not destination:
                    continue
                if (destination if direction == "in" else source) != seed:
                    continue
                amount = safe_int(msg.get("value"))
                comment = extract_comment(msg)
                if amount < 0 or not (amount or comment or msg.get("opcode") is not None):
                    continue
                cp = source if direction == "in" else destination
                classification, confidence, evidence = self.classify_counterparty(cp, comment, book)
                msg_hash = str(msg.get("hash") or "") or None
                created_lt = safe_int(msg.get("created_lt"))

                key = (
                    stable_id("message", msg_hash)
                    if msg_hash
                    else stable_id("message_fields", source, destination, created_lt or tx_hash, amount, comment)
                )
                if key in seen:
                    continue
                seen.add(key)
                bounced = msg.get("bounced") in (True, "true", 1)
                if bounced:
                    evidence.append("Bounced return message; excluded from service flow paths")
                if not success:
                    evidence.append("Transaction execution failed; delivery is not confirmed by this observation")
                movements.append(
                    Movement(
                        movement_id=key,
                        direction=direction,
                        source=source,
                        destination=destination,
                        amount_ton=amount / 1_000_000_000,
                        amount_nano=str(amount),
                        created_at=ts_to_iso(msg.get("created_at")) or ts_to_iso(tx.get("now")),
                        tx_hash=tx_hash,
                        tx_lt=tx_lt,
                        trace_id=str(tx["trace_id"]) if tx.get("trace_id") else None,
                        message_hash=msg_hash,
                        opcode=msg.get("opcode") if isinstance(msg.get("opcode"), int) else None,
                        decoded_opcode=str(msg.get("decoded_opcode") or "") or None,
                        comment=comment,
                        success=success,
                        classification=classification,
                        confidence=confidence,
                        evidence=evidence,
                        bounced=bounced,
                        message_created_lt=created_lt,
                    )
                )
        return movements
