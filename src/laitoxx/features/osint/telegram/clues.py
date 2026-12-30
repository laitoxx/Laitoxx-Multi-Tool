from __future__ import annotations

from laitoxx.features.utilities.ioc_extractor import Entity, extract_entities


def clues(report: dict) -> list[Entity]:
    if "messages" in report:
        found = [Entity("username", item["username"]) for item in report["authors"] if item["username"]]
        return found + extract_entities("\n".join(item["text"] for item in report["messages"]))
    names = [*report["usernames"], *(item["username"] for item in report["linked"])]
    phone = report["details"].get("phone")
    return ([Entity("username", name) for name in names if name] + ([Entity("phone", phone)] if phone else [])
            + extract_entities(report["about"]))
