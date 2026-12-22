from __future__ import annotations

import builtins
import sqlite3

import pytest

from laitoxx.app.reporting.common import ConsoleContext
from laitoxx.app.reporting.console_web import database_search
from laitoxx.features.osint import db_searcher


@pytest.fixture
def search(tmp_path, monkeypatch, console):
    (tmp_path / "bd").mkdir()
    monkeypatch.setattr(db_searcher, "PROJECT_ROOT", str(tmp_path))

    def run(query: str, **files: str) -> str:
        for name, text in files.items():
            (tmp_path / "bd" / name.replace("_", ".")).write_text(text, encoding="utf-8")
        monkeypatch.setattr(builtins, "input", lambda *_args: query)
        db_searcher.search_database()
        return console()

    run.folder = tmp_path / "bd"
    return run


def test_every_matching_line_is_reported_regardless_of_case(search):
    output = search("IVAN", people_csv="name;city\nIvan;Omsk\nPetr;Perm\nivan;Tver\n")
    assert output.count("┌─[ people.csv") == 2
    assert "city: Omsk" in output and "city: Tver" in output
    assert "Perm" not in output


def test_first_line_without_header_is_searched(search):
    output = search("first@example.org", dump_txt="first@example.org:one\nsecond@example.org:two\n")
    assert "Field 1: first@example.org:one" in output


def test_text_results_are_limited_per_file(search):
    output = search("row", big_txt="header\n" + "row\n" * 250)
    assert output.count("┌─[ big.txt") == 100


def test_sqlite_ignores_cyrillic_case_and_treats_wildcards_literally(search):
    connection = sqlite3.connect(search.folder / "people.db")
    connection.execute("CREATE TABLE people (name TEXT, login TEXT)")
    connection.executemany("INSERT INTO people VALUES (?, ?)", [("Иванов", "a_b"), ("Петров", "axb"), (None, None)])
    connection.commit()
    connection.close()
    by_name = search("ИВАНОВ")
    assert "name: Иванов" in by_name and "Петров" not in by_name
    by_login = search("a_b")
    assert "login: a_b" in by_login and "axb" not in by_login
    assert "No matches found" in search("O'Brien")


def test_bundled_catalog_is_not_a_user_database(search):
    (search.folder / "sites_db.json").write_text("github", encoding="utf-8")
    assert "No database files found" in search("github")


def test_report_counts_matches_and_sources(search):
    output = search("ivan", a_txt="ivan\nivan\n", b_txt="ivan\n")
    report = database_search(ConsoleContext("Database search", "ivan", output))
    assert [(metric.label, metric.value) for metric in report.metrics] == [("Matches", 3), ("Sources", 2)]
