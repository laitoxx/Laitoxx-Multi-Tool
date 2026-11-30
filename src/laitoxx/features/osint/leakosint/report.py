from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from .fields import (
    _ADDRESS_ORDER,
    _CARD_KEYS,
    _CATEGORY_ORDER,
    _ID_KEYS,
    _base_key,
    category_for,
    clean_text,
    format_date,
    humanize_key,
    icon_for,
    is_credential,
    is_dropped,
    mask_card,
    mask_value,
)


@dataclass
class LeakField:
    key: str
    label: str
    value: str
    category: str
    icon: str
    masked: bool = False


@dataclass
class LeakRecord:
    fields: list[LeakField] = field(default_factory=list)
    address: str = ""
    hidden: int = 0
    credentials_exposed: bool = False

    def value(self, *categories: str) -> list[str]:
        return [item.value for item in self.fields if item.category in categories]

    def title(self) -> str:
        for category in ("person", "email", "phone", "social"):
            values = self.value(category)
            if values:
                return values[0]
        return self.fields[0].value if self.fields else ""


@dataclass
class LeakDatabase:
    name: str
    description: str
    count: int
    records: list[LeakRecord] = field(default_factory=list)

    @property
    def hidden(self) -> int:
        return sum(record.hidden for record in self.records)

    @property
    def credentials_exposed(self) -> bool:
        return any(record.credentials_exposed for record in self.records)

    @property
    def categories(self) -> list[str]:
        found = {item.category for record in self.records for item in record.fields}
        return [category for category in _CATEGORY_ORDER if category in found]


@dataclass
class LeakReport:
    query: str
    databases: list[LeakDatabase] = field(default_factory=list)
    total_results: int = 0
    requests_left: int | None = None
    price: float | None = None
    search_time: float | None = None
    summary: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    addresses: list[tuple[str, int]] = field(default_factory=list)
    collected_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @property
    def found(self) -> bool:
        return bool(self.databases)

    @property
    def record_count(self) -> int:
        return sum(len(database.records) for database in self.databases)

    @property
    def hidden(self) -> int:
        return sum(database.hidden for database in self.databases)

    @property
    def credential_databases(self) -> int:
        return sum(database.credentials_exposed for database in self.databases)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["record_count"] = self.record_count
        data["hidden_sensitive_fields"] = self.hidden
        return data


def _assemble_address(record_fields: dict[str, str]) -> str:
    full = ""
    for key in ("address", "pointaddress", "deliveryaddress", "address2"):
        if record_fields.get(key):
            full = record_fields[key]
            break
    parts = []
    for key in _ADDRESS_ORDER:
        value = record_fields.get(key, "")
        if not value or value == "***" or (full and value.casefold() in full.casefold()):
            continue
        if key == "apartment":
            continue
        parts.append(value)
    if full:
        parts.append(full)
    text = ", ".join(dict.fromkeys(part for part in parts if part))
    return text if len(text) >= 4 and re.search(r"[^\W\d_]{3,}", text) else ""


def _parse_record(row: dict) -> LeakRecord:
    record = LeakRecord()
    address_parts: dict[str, str] = {}
    for key, raw in row.items():
        if isinstance(raw, (dict, list)):
            continue
        value = clean_text(raw)
        if not value or value.casefold() in {"null", "none", "nan", "-", "0", "undefined"}:
            continue
        if is_dropped(key):
            record.hidden += 1
            if is_credential(key):
                record.credentials_exposed = True
            continue
        base = _base_key(key)
        masked = False
        if base in _CARD_KEYS or "creditcard" in base or "cardnumber" in base:
            value, masked = mask_card(value), True
        elif base in _ID_KEYS:
            value, masked = mask_value(value), True
        category = category_for(key)
        value = format_date(key, value)[:500]
        if category == "address":
            address_parts.setdefault(base, value)
        record.fields.append(LeakField(clean_text(key), humanize_key(key), value, category, icon_for(category), masked))
    order = {name: index for index, name in enumerate(_CATEGORY_ORDER)}
    record.fields.sort(key=lambda item: order.get(item.category, 99))
    record.address = _assemble_address(address_parts)
    return record


def _norm_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    return digits if 7 <= len(digits) <= 15 else ""


def _summarize(databases: list[LeakDatabase]) -> tuple[dict[str, list[tuple[str, int]]], list[tuple[str, int]]]:
    buckets: dict[str, Counter] = {key: Counter() for key in (
        "names", "phones", "emails", "birthdays", "usernames", "social", "cities", "companies", "vehicles", "ips",
    )}
    display: dict[tuple[str, str], str] = {}
    addresses: Counter = Counter()

    def add(bucket: str, value: str, shown: str | None = None) -> None:
        key = value.casefold()
        if not key:
            return
        buckets[bucket][key] += 1
        display.setdefault((bucket, key), shown or value)

    for database in databases:
        for record in database.records:
            by_key = {_base_key(item.key): item.value for item in record.fields}
            full_name = by_key.get("fullname") or by_key.get("name")
            if not full_name:
                pieces = [by_key.get(name, "") for name in ("lastname", "firstname", "middlename")]
                full_name = " ".join(piece for piece in pieces if piece)
            if full_name and not re.search(r"\d|@", full_name):
                add("names", " ".join(word.capitalize() for word in full_name.split()))
            for item in record.fields:
                base = _base_key(item.key)
                if item.category == "phone":
                    phone = _norm_phone(item.value)
                    if phone:
                        add("phones", phone, "+" + phone if len(phone) > 10 else phone)
                elif item.category == "email" and "@" in item.value:
                    for email in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", item.value):
                        add("emails", email.lower())
                elif base in {"bday", "birthday", "dob", "birthdate"}:
                    add("birthdays", item.value.split(" ")[0])
                elif base in {"nickname", "login", "username", "skype"}:
                    add("usernames", item.value)
                elif base == "vkid" and item.value.isdigit():
                    add("social", f"vk.com/id{item.value}")
                elif base == "telegramid" and item.value.isdigit():
                    add("social", f"Telegram ID {item.value}")
                elif base in {"link", "url"} and item.value.startswith(("http", "vk.com", "t.me", "ok.ru")):
                    add("social", item.value)
                elif base == "city" and item.value != "***":
                    add("cities", item.value)
                elif base in {"company", "companyname", "work"}:
                    add("companies", item.value)
                elif base in {"autonumber", "plate"}:
                    add("vehicles", item.value.upper())
                elif item.category == "network" and base in {"ip", "ipaddress", "lastip"}:
                    add("ips", item.value)
            if record.address:
                addresses[record.address] += 1
    summary = {
        bucket: [(display[(bucket, key)], count) for key, count in counter.most_common(30)]
        for bucket, counter in buckets.items()
        if counter
    }
    return summary, addresses.most_common(40)


def parse_response(query: str, data: dict) -> LeakReport:
    report = LeakReport(query=query)
    report.requests_left = data.get("free_requests_left")
    report.price = data.get("price")
    report.search_time = data.get("search time")
    listing = data.get("List") if isinstance(data.get("List"), dict) else {}
    for name, payload in listing.items():
        if not isinstance(payload, dict) or name == "No results found":
            continue
        rows = payload.get("Data") if isinstance(payload.get("Data"), list) else []
        records = [_parse_record(row) for row in rows if isinstance(row, dict)]
        records = [record for record in records if record.fields or record.hidden]
        if not records:
            continue
        count = payload.get("NumOfResults")
        report.databases.append(
            LeakDatabase(
                name=clean_text(name),
                description=clean_text(payload.get("InfoLeak", "")),
                count=int(count) if isinstance(count, int) else len(records),
                records=records,
            )
        )
    report.databases.sort(key=lambda database: (-len(database.categories), -database.count, database.name.casefold()))
    report.total_results = sum(database.count for database in report.databases)
    report.summary, report.addresses = _summarize(report.databases)
    return report


def leakosint_search(query: str, *, cancelled=None) -> LeakReport:
    from .client import search

    return parse_response(query, search(query, cancelled=cancelled))
