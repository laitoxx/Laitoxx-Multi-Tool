from __future__ import annotations

from collections import defaultdict
from importlib import import_module
from typing import Any

# I shorten the answers for reading: the complete result stays available with --json and in reports.
SAMPLES = ("example.com", "192.0.2.1", "a@example.com", "+442079460958", "sample")


def filled(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: item for key, item in ((key, filled(item)) for key, item in value.items()) if item not in ("", None, [], {})}
    return [filled(item) for item in value] if isinstance(value, list) else value


def _findings(report: dict, module: str) -> list[dict]:
    describe = import_module(f"laitoxx.features.{module}.findings").describe
    rows = []
    for item in report["findings"]:
        title, advice = describe(item)
        rows.append({"severity": item["severity"], "title": title, "advice": advice})
    return rows


def email_message(report: dict) -> dict:
    keys = ("subject", "date", "sender", "to", "reply_to", "return_path", "origin_ip", "route", "dmarc_policy", "links", "image_hosts",
            "forms", "attachments")
    result = {"risk": report["risk"], "findings": _findings(report, "osint.email_message"),
              "sender_identity": {"confirmed": "confirmed", "failed": "not confirmed"}.get(report["sender_state"], report["sender_state"])}
    result |= {key: report[key] for key in keys} | {"authentication": report["authentication"]["results"], "signatures": report["signatures"]}
    if report["risk"] == "none":
        result["note"] = "The absence of signs does not prove that the email is safe"
    if not report["dns_checked"]:
        result["signature_note"] = "Keys were not requested from DNS, so signatures are not verified"
    return filled(result)


def site(report: dict) -> dict:
    result = {key: value for key, value in report.items() if key not in {"history", "comparison", "findings"}}
    result["score_note"] = "0 to 100, counts only the listed findings"
    return filled({"findings": _findings(report, "web_audit.site_passport"), **result})


def contact(report: dict) -> dict:
    rows = report["results"]
    result = {key: report[key] for key in ("query", "phone_profile", "mail_domain") if key in report}
    result["found"] = [
        {"source": row["source"], "url": row["final_url"] or row["url"], "information": row["information"], "profiles": row["profiles"]}
        for row in rows if row["status"] == "found"]
    result["not_found"] = [row["source"] for row in rows if row["status"] == "no_data"]
    # I name the sources without an answer, because silence is not a proof of absence.
    result["unchecked"] = {row["source"]: row["reason"] for row in rows if row["status"] == "unchecked"}
    return result


def username(report: dict) -> dict:
    rows, unchecked = report["results"], defaultdict(list)
    for row in rows:
        if row["status"] not in {"confirmed", "probable", "not_found"}:
            unchecked[row["status"]].append(row["site"])
    found = [filled({key: value for key, value in row.items() if key != "profile_url" or value != row["url"]})
             for row in rows if row["status"] in {"confirmed", "probable"}]
    missing = [row["site"] for row in rows if row["status"] == "not_found"]
    return {
        "username": report["username"], "requested": len(rows), "found": found,
        "not_found": missing if len(missing) <= 50 else len(missing),
        "no_answer": dict(unchecked), "note": report["confidence_scope"],
    }


def related_steps() -> dict[str, list[str]]:
    # I find the fitting types by trying sample values, so the list always agrees with the steps themselves.
    transforms = import_module("laitoxx.app.transforms")
    model = import_module("laitoxx.shared.graph.model")
    steps = defaultdict(list)
    for kind in model.NODE_TYPES:
        nodes = [model.Node.from_type(value, kind) for value in SAMPLES]
        for name in dict.fromkeys(step.identifier for node in nodes for step, _value in transforms.transforms_for(node)):
            steps[name].append(kind)
    return dict(steps)


def cipher_help() -> str:
    specs = import_module("laitoxx.features.utilities.text_cipher_engine").SPECS
    decodable = ", ".join(spec.identifier for spec in specs if spec.reversible)
    keyed = ", ".join(spec.identifier for spec in specs if "key" in spec.parameters)
    return (f"Method. These support both encode and decode: {decodable}. rot13, rot18, rot47 and atbash "
            f"work the same in both directions. The others only convert with encode. A key is used by: {keyed}")
