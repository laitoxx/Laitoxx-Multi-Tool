from __future__ import annotations

import re

from laitoxx.shared.reports import Callout, Metric, Section
from laitoxx.shared.reports.text_parser import parse_console

from .common import ConsoleContext, new_report, subject_of


def database_search(context: ConsoleContext):
    sections = parse_console(context.text, "Matches", mono_text=True)
    query = subject_of(context.input)
    report = new_report("database_search", "Local Database Search", context, query, "Matches in locally stored data sets")
    sources = re.findall(
        r"(?m)^┌─\[ (.+?)(?: \((?:Parquet|MongoDB BSON)\)| -> Table: .+? \(SQLite\))? \]─", context.text
    )
    matches, files = len(sources), len(set(sources))
    report.metrics = [Metric("Matches", matches, "accent" if matches else "neutral"), Metric("Sources", files)]
    if not matches:
        sections.insert(0, Section("Result").add(Callout(text="No matches were found for this query.", tone="info")))
    report.sections = sections
    return report
