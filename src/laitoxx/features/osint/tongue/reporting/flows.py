from html import escape


def render_flow_section(report):
    flow = report.get("fund_flows") or {}
    if not flow:
        return ""
    rows = []
    for path in flow.get("paths", [])[:500]:
        service = path.get("service") or {}
        values = (
            path.get("kind"),
            path.get("endpoint"),
            service.get("label"),
            service.get("country") or "Unknown",
            path.get("hops"),
            path.get("confidence"),
            service.get("source"),
            service.get("country_source") or "",
            " -> ".join(path.get("addresses", [])),
        )
        rows.append("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in values) + "</tr>")
    coverage = flow.get("coverage") or {}
    sources = "<br>".join(
        escape(f"{row.get('status')}: {row.get('url')} ({row.get('fetched_at', '')})")
        for row in flow.get("sources", [])
    )
    direct = []
    for row in (flow.get("direct_counterparties", []) + flow.get("token_counterparties", []))[:500]:
        values = (
            row.get("direction"),
            row.get("address"),
            row.get("count"),
            str(row.get("amount_nano") or row.get("amount_raw")) + " / " + row.get("asset", "nanoton"),
        )
        direct.append("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in values) + "</tr>")
    return (
        "<section><h2>Possible service entry / exit</h2>"
        "<p>Country describes the service according to CoinGecko, not the wallet owner or fiat destination. "
        "Paths do not prove fiat conversion, common control, or movement of the same funds. "
        "Multi-hop paths cover native TON. Direct jetton transfers retain their master and raw units; swaps are not traced.</p>"
        "<table><tr><th>Direction</th><th>Endpoint</th><th>Service</th><th>Service country</th>"
        "<th>Hops</th><th>Heuristic score</th><th>Label source</th><th>Country source</th><th>Path</th></tr>"
        + ("".join(rows) or "<tr><td>No service candidates within the loaded coverage.</td></tr>")
        + "</table><h3>Direct incoming / outgoing addresses</h3><table><tr><th>Direction</th>"
        "<th>Address</th><th>Messages</th><th>Amount (raw units / asset)</th></tr>"
        + "".join(direct)
        + f"</table><details><summary>Coverage and public sources</summary><p>{escape(str(coverage))}</p>"
        + sources
        + "</details></section>"
    )
