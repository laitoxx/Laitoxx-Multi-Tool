from __future__ import annotations

from collections import Counter

from .models import CheckResult


class DigitalPortrait:


    def __init__(
        self,
        username: str,
        results: list[CheckResult],
        alt_results: dict[str, list[CheckResult]] | None = None,
    ):
        self.username = username
        self.results = results
        self.alt_results = alt_results or {}

    @property
    def found_results(self) -> list[CheckResult]:
        return [r for r in self.results if r.is_found]

    def generate(self) -> dict:

        found = self.found_results
        total = len(self.results)
        found_count = len(found)


        cat_counter = Counter(r.category for r in found)


        tag_counter: Counter = Counter()
        for r in found:
            if r.tags:
                tag_counter.update(tag.casefold() for tag in r.tags)
            elif r.category != "other":
                tag_counter[r.category] += 1


        presence_score = found_count / max(total, 1)


        active = sorted(r.site_name for r in found)


        avatars = {r.site_name: r.avatar_url for r in found if r.avatar_url}


        alt_accounts: dict[str, int] = {}
        for nick, nick_results in self.alt_results.items():
            hits = sum(1 for r in nick_results if r.is_found)
            if hits > 0:
                alt_accounts[nick] = hits


        times = [r.response_time_ms for r in self.results if r.response_time_ms > 0]
        avg_response = sum(times) / len(times) if times else 0


        confidences = [r.confidence for r in found if r.confidence > 0]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        high_conf = sum(1 for c in confidences if c >= 0.7)


        waf_blocked = sum(1 for r in self.results if r.status == "waf_blocked")


        retried = sum(1 for r in self.results if r.retry_count > 0)

        return {
            "username": self.username,
            "total_checked": total,
            "total_found": found_count,
            "presence_score": round(presence_score, 3),
            "category_breakdown": dict(cat_counter.most_common()),
            "active_platforms": active,
            "provider_topics": [tag for tag, _ in tag_counter.most_common(5) if tag != "other"],
            "avatar_urls": avatars,
            "alt_accounts": alt_accounts,
            "avg_response_ms": round(avg_response, 1),
            "errors": sum(1 for r in self.results if r.status in {"error", "network_error"}),
            "timeouts": sum(1 for r in self.results if r.status == "timeout"),
            "avg_confidence": round(avg_confidence, 3),
            "high_confidence_count": high_conf,
            "waf_blocked": waf_blocked,
            "retried_sites": retried,
        }

    def to_text(self) -> str:

        p = self.generate()

        lines = []
        lines.append("=" * 60)
        lines.append(f"  DIGITAL PORTRAIT: @{p['username']}")
        lines.append("=" * 60)
        lines.append("  Accounts sharing a handle may belong to different people.")
        lines.append("")


        lines.append(f"  Fraction of providers with hits: {p['presence_score']:.1%}")
        lines.append(f"  Found: {p['total_found']} / {p['total_checked']} sites")
        lines.append(f"  Account existence confidence: {p['avg_confidence']:.0%}  (High: {p['high_confidence_count']})")
        lines.append(f"  Avg Response: {p['avg_response_ms']:.0f}ms")
        status_parts = []
        if p["errors"]:
            status_parts.append(f"Errors: {p['errors']}")
        if p["timeouts"]:
            status_parts.append(f"Timeouts: {p['timeouts']}")
        if p["waf_blocked"]:
            status_parts.append(f"WAF Blocked: {p['waf_blocked']}")
        if p["retried_sites"]:
            status_parts.append(f"Retried: {p['retried_sites']}")
        if status_parts:
            lines.append(f"  {' | '.join(status_parts)}")
        lines.append("")


        lines.append("  --- Category Breakdown ---")
        for cat, count in p["category_breakdown"].items():
            lines.append(f"    {cat.capitalize():<20} {count} sites")
        lines.append("")


        if p["provider_topics"]:
            interests_str = ", ".join(i.capitalize() for i in p["provider_topics"])
            lines.append(f"  Provider topics (not personal interests): {interests_str}")
            lines.append("")


        lines.append(f"  --- Active Platforms ({len(p['active_platforms'])}) ---")
        for i, platform in enumerate(p["active_platforms"], 1):
            lines.append(f"    {i:>3}. {platform}")
        lines.append("")


        described = [r for r in self.found_results if r.profile_facts or r.profile_links]
        if described:
            lines.append(f"  --- Public profile data ({len(described)}) ---")
            for result in described:
                parts = [f"{name.replace('_', ' ')}: {value}" for name, value in result.profile_facts.items()]
                parts += [f"link: {link}" for link in result.profile_links]
                lines.append(f"    {result.site_name}: {'; '.join(parts)}")
            lines.append("")


        if p["avatar_urls"]:
            lines.append(f"  --- Avatars ({len(p['avatar_urls'])}) ---")
            for site, url in list(p["avatar_urls"].items())[:10]:
                lines.append(f"    {site}: {url}")
            lines.append("")


        if p["alt_accounts"]:
            lines.append("  --- Search variants with hits (ownership unverified) ---")
            for nick, hits in sorted(p["alt_accounts"].items(), key=lambda x: -x[1]):
                lines.append(f"    @{nick} - {hits} hits")
            lines.append("")

        lines.append("=" * 60)
        return "\n".join(lines)
