from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from laitoxx.shared.identifiers import handle, web_url


def _links(profile):
    own = web_url(profile.profile_url)
    result = set()
    for value in profile.links:
        canonical = web_url(value)
        if canonical and canonical != own:
            parts = urlsplit(canonical)
            if parts.path != "/" or parts.query:
                result.add(canonical)
    return result


def _avatar_distance(first, second):
    try:
        if len(first) != 16 or len(second) != 16:
            return None
        left, right = int(first, 16), int(second, 16)
        if not (8 <= left.bit_count() <= 56 and 8 <= right.bit_count() <= 56):
            return None
        return (left ^ right).bit_count()
    except (ValueError, TypeError):
        return None


def correlate_profiles(first, second, *, common_avatars=frozenset()) -> dict:
    score, reasons, conflicts, signals = 0, [], [], []

    def signal(name, weight, explanation):
        nonlocal score
        score += weight
        signals.append({"kind": name, "weight": weight, "detail": explanation})
        reasons.append(explanation)

    left, right = handle(first.username), handle(second.username)
    if left and left == right:
        signal("handle", 8, "Exact handle match; handles can be reused by unrelated people")
    elif left and right and min(len(left), len(right)) >= 6:
        ratio = SequenceMatcher(None, left, right).ratio()
        if ratio >= 0.85:
            signal("handle_variant", 3, "Similar handle spelling; weak search lead")
    first_url, second_url = web_url(first.profile_url), web_url(second.profile_url)
    a_links, b_links = _links(first), _links(second)
    forward, reverse = bool(second_url and second_url in a_links), bool(first_url and first_url in b_links)
    if forward and reverse:
        signal("reciprocal_links", 65, "Both public profiles explicitly link to one another")
    elif forward or reverse:
        signal("profile_link", 40, "One public profile explicitly links to the other; not independently verified")
    shared = sorted(a_links & b_links)
    if shared:
        signal("shared_links", 15, "Shared non-root public links: " + ", ".join(shared[:3]))
    if (
        first.display_name.strip()
        and len(first.display_name.strip()) >= 4
        and first.display_name.strip().casefold() == second.display_name.strip().casefold()
    ):
        signal("display_name", 5, "Exact display name; names are not unique")
    distance = _avatar_distance(first.avatar_hash, second.avatar_hash)
    if first.avatar_hash in common_avatars or second.avatar_hash in common_avatars:
        reasons.append("Repeated avatar across at least three profiles ignored as a possible stock image")
    elif distance is not None and distance <= 8:
        signal(
            "avatar",
            10 if distance == 0 else 6,
            f"Similar non-uniform avatar (Hamming distance {distance}/64); images can be copied",
        )
    elif first.avatar_hash and second.avatar_hash and distance is None:
        reasons.append("Invalid or low-information avatar ignored")
    if min(len(first.bio.strip()), len(second.bio.strip())) >= 40:
        ratio = SequenceMatcher(None, first.bio[:2000].casefold(), second.bio[:2000].casefold()).ratio()
        if ratio >= 0.9:
            signal("bio", 8, "Long public biography text is similar; may be copied")
    same_platform = bool(first.platform and first.platform.casefold() == second.platform.casefold())
    if same_platform and first.account_id and second.account_id and first.account_id != second.account_id:
        conflicts.append("Different stable IDs on the same platform: distinct accounts, owner identity unknown")
    if first_url and first_url == second_url:
        conflicts.append("Duplicate observation of the same profile, not independent corroboration")
    if conflicts:
        score = min(score, 29)
    linked = forward or reverse
    verdict = "insufficient_evidence"
    if not conflicts and forward and reverse and score >= 70:
        verdict = "strong_public_association"
    elif not conflicts and linked:
        verdict = "possible_public_association"
    return {
        "score": min(score, 95),
        "score_kind": "heuristic association, not probability",
        "verdict": verdict,
        "reasons": reasons or ["No comparable public evidence"],
        "conflicts": conflicts,
        "signals": signals,
        "limitations": "Public association does not prove a person's legal identity or account control.",
        "first": asdict(first),
        "second": asdict(second),
    }


def _candidate_pairs(profiles, limit, cancelled):
    urls, link_index = defaultdict(list), defaultdict(list)
    links = [_links(profile) for profile in profiles]
    canonical = [web_url(profile.profile_url) for profile in profiles]
    for index, url in enumerate(canonical):
        if url:
            urls[url].append(index)
        for link in links[index]:
            link_index[link].append(index)
    pairs, seen = [], set()

    def add(first, second):
        if first == second:
            return
        key = min(first, second), max(first, second)
        if key not in seen:
            seen.add(key)
            pairs.append(key)


    for reciprocal in (True, False):
        for first, outgoing in enumerate(links):
            if cancelled and cancelled():
                return []
            for link in sorted(outgoing):
                for second in urls.get(link, ()):
                    if (canonical[first] in links[second]) == reciprocal:
                        add(first, second)
                        if len(pairs) >= limit:
                            return pairs
    for members in link_index.values():
        for index, first in enumerate(members):
            for second in members[index + 1 :]:
                add(first, second)
                if len(pairs) >= limit:
                    return pairs
    for first in range(len(profiles)):
        for second in range(first + 1, len(profiles)):
            add(first, second)
            if len(pairs) >= limit:
                return pairs
    return pairs


def correlate_many(profiles, cancelled=None, max_comparisons=2000) -> list[dict]:
    if max_comparisons <= 0 or (cancelled and cancelled()):
        return []
    counts = Counter(p.avatar_hash for p in profiles if p.avatar_hash)
    common = frozenset(value for value, count in counts.items() if count >= 3)
    pairs = _candidate_pairs(profiles, max_comparisons, cancelled)
    results = []
    for first, second in pairs:
        if cancelled and cancelled():
            return []
        results.append(correlate_profiles(profiles[first], profiles[second], common_avatars=common))
    results.sort(key=lambda item: (-item["score"], item["first"]["platform"], item["second"]["platform"]))
    if results:
        possible = len(profiles) * (len(profiles) - 1) // 2
        results[0]["coverage"] = {
            "profiles": len(profiles),
            "pairs_compared": len(results),
            "possible_pairs": possible,
            "limit": max_comparisons,
            "truncated": possible > len(results),
            "priority": "reciprocal links, one-way links, shared links, remaining pairs",
        }
    return results
