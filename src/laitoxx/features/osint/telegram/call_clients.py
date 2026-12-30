from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CallClient:
    name: str
    first: str
    last: str
    versions: tuple[str, ...]


def _ascending(numbers: str) -> tuple[str, ...]:
    # I sort the versions as text, because every official client does the same: 10.0.0 goes before 7.0.0.
    return tuple(sorted(item if "." in item else f"{item}.0.0" for item in numbers.split()))


def _android(first: str, last: str, numbers: str) -> CallClient:
    return CallClient("android", first, last, _ascending(numbers))


def _desktop(first: str, last: str, numbers: str) -> CallClient:
    return CallClient("desktop", first, last, _ascending(numbers)[::-1])


def _ios(first: str, last: str, numbers: str, legacy: bool = False) -> CallClient:
    # I put 2.4.4 at the end: iOS keeps the old library apart from the others and reverses the whole list.
    return CallClient("ios", first, last, _ascending(numbers)[::-1] + (("2.4.4",) if legacy else ()))


# I took the lists from the source code of the clients at their release commits. An empty last version means the latest known release.
CLIENTS = (
    _android("9.4.3", "11.9.0", "2.4.4 2.7.7 5 6 7 8 9 10 11"),
    _android("11.9.1", "12.10.1", "2.4.4 2.7.7 5 7 8 9 10 11 12 13"),
    _android("12.10.2", "12.10.3", "2.7.7 5 7 8 9 10 11 12 13"),
    _android("12.10.4", "13.3.1", "2.7.7 5 7 8 9 10 11 12 13 18 19"),
    _android("13.4.0", "", "7 8 9 10 11 12 13"),
    _ios("8.8", "10.9.2", "2.7.7 5 6 7 8 9 10 11", legacy=True),
    _ios("10.10", "11.5.3", "2.7.7 5 7 8 9 10 11", legacy=True),
    _ios("11.6", "11.7.2", "2.7.7 5 7 8 9 10 11 12 13", legacy=True),
    _ios("11.8", "12.8", "2.7.7 5 7 8 9 10 11 12 13"),
    _ios("12.9", "12.9.2", "2.7.7 5 7 8 9 10 11 12 13 14"),
    _ios("13.0.0", "13.2", "2.7.7 5 7 8 9 10 11 12 13 14 18 19"),
    _ios("13.5", "", "7 8 9 10 11 12 13 14 18 19"),
    _desktop("3.7.5", "5.2.3", "2.4.4 2.7.7 5 6 7 8 9 10 11"),
    _desktop("5.2.4", "5.13.1", "2.4.4 2.7.7 5 7 8 9 10 11"),
    _desktop("5.14.0", "7.4.7", "2.7.7 5 7 8 9 10 11 12 13"),
    _desktop("7.5.0", "", "7 8 9 10 11 12 13"),
    CallClient("telegram_x", "", "", _ascending("7 8 9 10 12 13")),
    CallClient("web", "", "", ("13.0.0",)),
)


def identify(versions: list[str]) -> dict:
    # I report a match without the order separately: it says less, because clients with one set differ only by the order.
    sent = tuple(versions)
    found, match = [item for item in CLIENTS if item.versions == sent], "exact"
    if not found:
        found, match = [item for item in CLIENTS if sorted(item.versions) == sorted(sent)], "set"
    return {"match": match if found else "unknown",
            "clients": [{"client": item.name, "first": item.first, "last": item.last} for item in found]}
