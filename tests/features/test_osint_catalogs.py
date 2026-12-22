from __future__ import annotations

from laitoxx.features.osint.contact_lookup.catalog import EMAIL_SOURCES, PHONE_SOURCES, lookup_url
from laitoxx.features.osint.google_dorks import OPERATORS


def test_discontinued_google_operators_are_absent():
    names = {operator["name"] for operator in OPERATORS.values()}
    assert not names & {"cache", "info", "link", "phonebook"}
    assert {"site", "filetype", "custom"} <= names
    assert list(OPERATORS) == [str(number) for number in range(1, len(OPERATORS) + 1)]


def test_every_contact_source_builds_a_query_specific_url():
    for sources, first, second in (
        (PHONE_SOURCES, "+79990000000", "+79990000001"),
        (EMAIL_SOURCES, "one@mail.ru", "two@mail.ru"),
    ):
        for source in sources:
            assert lookup_url(source, first) != lookup_url(source, second), source.id
