from __future__ import annotations

from laitoxx.features.web_audit.site_passport.findings import describe
from laitoxx.shared.reports import Bullets, Chips, Finding, Findings, KeyValues, Metric, Report, Table

_AREAS = {
    "response": "Page", "tls": "Certificate", "upgrade": "HTTPS redirect", "public": "Public files",
    "cms": "CMS version", "files": "Private files", "cors": "Cross-origin access", "redirects": "Open redirects",
}


def _findings(items: list[dict]) -> Findings:
    return Findings(items=[Finding(item["severity"], *describe(item)) for item in items])


def _comparison(report: Report, data: dict | None) -> None:
    if not data:
        return
    section = report.section("Changes since the previous check", intro=(
        f"Previous check: {data['previous_at'][:16].replace('T', ' ')} UTC, score {data['previous_score']}/100."
        + ("" if data["same_checks"] else " Only checks completed in both runs are compared.")
    ))
    section.add(Table(title="New problems", columns=["Severity", "Problem"],
                      rows=[[item["severity"], describe(item)[0]] for item in data["added"]]))
    section.add(Table(title="Resolved problems", columns=["Severity", "Problem"],
                      rows=[[item["severity"], describe(item)[0]] for item in data["resolved"]]))
    section.add(Table(title="Changed settings", columns=["What", "Before", "After"], rows=[
        [change["what"], *("present" if value == "+" else value or "absent" for value in (change["before"], change["after"]))]
        for change in data["changes"]
    ]))


def site_passport(data: dict) -> Report:
    response, tls, public, comparison = data["response"], data["tls"], data["public_files"], data.get("comparison")
    score, items = data["score"], data["findings"]
    problems = sum(item["severity"] != "info" for item in items)
    report = Report("site_passport", "Site Passport", subject=data["url"],
                    subtitle=response.get("title") or "Response, certificate, technologies and protection settings")
    report.metrics = [
        Metric("Grade", f"{data['grade']} ({score}/100)", "good" if score >= 75 else "medium" if score >= 40 else "high"),
        Metric("Problems", problems, "medium" if problems else "good"),
        Metric("Status", response.get("status", "n/a")),
        Metric("Cert days left", tls.get("days_left", "n/a")),
    ]
    if comparison:
        change = comparison["score_change"]
        report.metrics.append(Metric("Score change", f"{change:+d}", "good" if change > 0 else "high" if change < 0 else "neutral"))
    report.summary = f"{data['url']} is graded {data['grade']} with {problems} problem(s) found."
    _comparison(report, comparison)
    report.section("Findings").add(_findings(items))
    report.section("Technologies").add(Table(
        columns=["Technology", "Version", "Category", "Evidence"],
        rows=[[item["name"], item["version"], item["category"], item["evidence"]] for item in data["technologies"]],
    ))
    if response:
        page = report.section("Response")
        page.add(KeyValues(rows=[("Final address", response["final_url"]), ("Status", f"{response['status']} {response['reason']}"),
                                 ("Response time", f"{response['elapsed_ms']} ms")], columns=2))
        page.add(Bullets(title="Redirects", items=[f"{hop['status']} {hop['url']}" for hop in response["redirects"]], ordered=True))
        page.add(Table(title="Headers", columns=["Header", "Value"], rows=[[*pair] for pair in response["headers"].items()], mono=(1,)))
        page.add(Table(title="Cookies", columns=["Name", "Secure", "HttpOnly", "SameSite"], rows=[
            [cookie["name"], "yes" if cookie["secure"] else "no", "yes" if cookie["http_only"] else "no", cookie["same_site"] or "-"]
            for cookie in data["cookies"]
        ]))
    if tls:
        issuer = " / ".join(str(value) for value in (tls.get("issuer") or {}).values())
        section = report.section("Certificate")
        section.add(KeyValues(rows=[("Protocol", tls.get("protocol")), ("Cipher", tls.get("cipher")), ("Issuer", issuer),
                                    ("Valid until", tls.get("not_after"))], columns=2))
        section.add(Chips(title="Names", items=[(name, "") for name in (tls.get("san") or [])[:80]]))
    if public:
        section = report.section("Public files")
        section.add(KeyValues(rows=[("robots.txt", "present" if public["robots"] else "absent"),
                                    ("security.txt", "present" if public["security_txt"] else "absent"),
                                    ("Sitemap addresses", public["sitemap_urls"])], columns=2))
        section.add(Bullets(title="Closed to search engines", items=public["disallowed"], mono=True))
    if data["errors"]:
        report.section("Incomplete checks").add(Table(columns=["Check", "Reason"], rows=[
            [_AREAS.get(name, name), message] for name, message in data["errors"].items()
        ]))
    if len(data["history"]) > 1:
        report.section("Check history").add(Table(columns=["Date (UTC)", "Score", "Grade"], rows=[
            [run["collected_at"][:16].replace("T", " "), run["score"], run["grade"]] for run in reversed(data["history"])
        ]))
    report.meta = [("Tool", "Site Passport"), ("Collected", data["collected_at"][:19])]
    return report
