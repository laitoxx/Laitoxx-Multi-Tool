from __future__ import annotations

import re

from .parser import ParsedMessage, domain_of, organization

_METHODS = {"spf", "dkim", "dmarc", "arc", "compauth"}
_DOMAIN_KEYS = {
    "spf": ("smtp.mailfrom", "smtp.helo"), "dkim": ("header.d", "header.i"), "dmarc": ("header.from",), "arc": ("header.d",),
    "compauth": (),
}


def _segments(value: str) -> list[str]:
    parts, depth, current = [], 0, []
    for char in value:
        depth += (char == "(") - (char == ")" and depth > 0)
        if char == ";" and not depth:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    parts.append("".join(current).strip())
    return [part for part in parts if part]


def parse_results(value: str) -> tuple[str, list[dict]]:
    segments = _segments(" ".join(value.split()))
    server, results = "", []
    for index, segment in enumerate(segments):
        match = re.match(r"([a-z-]+)(?:/\d+)?\s*=\s*([a-z]+)", segment, re.I)
        if not match:
            if index == 0:
                server = segment.split()[0].casefold()
            continue
        method, result = match.group(1).casefold(), match.group(2).casefold()
        if method not in _METHODS:
            continue
        properties = dict(re.findall(r"\b([a-z]+\.[a-z]+)=\"?([^\s;\"]+)", re.sub(r"\([^()]*\)", " ", segment), re.I))
        subject = next((properties[key] for key in _DOMAIN_KEYS[method] if key in properties), "")
        comment = re.search(r"\(([^()]*)\)", segment)
        results.append({
            "method": method, "result": result, "domain": (domain_of(subject) or subject.strip("@")).casefold(),
            "detail": comment.group(1).strip()[:200] if comment else "",
        })
    return server, results


def collect_results(parsed: ParsedMessage, hops: list[dict]) -> dict:
    reports = [parse_results(value) for value in parsed.values("Authentication-Results")]
    server, results = reports[0] if reports else ("", [])
    # I keep only the topmost server, because lower lines could have been written by the sender.
    for other, extra in reports[1:]:
        if other == server and server:
            results += [item for item in extra if item not in results]
    if not any(item["method"] == "spf" for item in results):
        fallback = re.match(r"\s*([a-z]+)", parsed.first("Received-SPF"), re.I)
        if fallback:
            results.append({"method": "spf", "result": fallback.group(1).casefold(),
                            "domain": domain_of(parsed.first("Return-Path")), "detail": "Received-SPF"})
    receivers = {organization(hop["by"]) for hop in hops if "." in hop["by"]}
    return {"server": server, "confirmed": bool(server) and organization(server) in receivers, "results": results}


def results_of(auth: dict, method: str) -> list[dict]:
    return [item for item in auth["results"] if item["method"] == method]


def aligned(first: str, second: str) -> bool:
    return bool(first and second) and organization(first) == organization(second)


def sender_state(auth: dict, signatures: list[dict], domain: str) -> str:
    # I call the sender confirmed only when a passed check belongs to the domain shown in the From line.
    if any(item["signature"] == "valid" and aligned(item["domain"], domain) for item in signatures):
        return "confirmed"
    results = {item["result"] for item in results_of(auth, "dmarc")}
    if "fail" in results:
        return "failed"
    if "pass" in results:
        return "confirmed" if auth["confirmed"] else "claimed"
    if any(item["result"] == "pass" and aligned(item["domain"], domain) for item in results_of(auth, "dkim")):
        return "confirmed" if auth["confirmed"] else "claimed"
    return "unknown"
