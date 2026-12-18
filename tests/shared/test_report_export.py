from __future__ import annotations

import csv
import json

from laitoxx.shared.report_export import write_csv_rows, write_json_report


def test_json_report_creates_parents_and_keeps_unicode(tmp_path):
    path = write_json_report(tmp_path / "nested" / "report.json", {"name": "\u043e\u0442\u0447\u0451\u0442", "n": 1})
    text = path.read_text(encoding="utf-8")
    assert "\u043e\u0442\u0447\u0451\u0442" in text
    assert json.loads(text) == {"name": "\u043e\u0442\u0447\u0451\u0442", "n": 1}


def test_csv_rows_use_bom_and_ignore_extra_fields(tmp_path):
    path = write_csv_rows(
        tmp_path / "out" / "rows.csv",
        ["host", "port"],
        [{"host": "example.org", "port": 443, "extra": "dropped"}, {"host": "\u0445\u043e\u0441\u0442"}],
    )
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows == [{"host": "example.org", "port": "443"}, {"host": "\u0445\u043e\u0441\u0442", "port": ""}]
