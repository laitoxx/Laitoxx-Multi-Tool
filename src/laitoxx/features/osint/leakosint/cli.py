from __future__ import annotations

from .report import leakosint_search


def person_search(value: str | None = None):
    query = (value if value is not None else input()).strip()
    report = leakosint_search(query)
    print(f"LeakOSINT: {report.query}")
    print(f"Databases: {len(report.databases)}  Records: {report.record_count}  Hidden sensitive fields: {report.hidden}")
    for key, values in report.summary.items():
        print(f"\n{key}:")
        for item, count in values[:15]:
            print(f"  {item}" + (f"  x{count}" if count > 1 else ""))
    if report.addresses:
        print("\naddresses:")
        for item, count in report.addresses[:15]:
            print(f"  {item}" + (f"  x{count}" if count > 1 else ""))
    for database in report.databases:
        print(f"\n[{database.name}] {database.count}")
        for record in database.records[:20]:
            print("  " + "; ".join(f"{item.label}: {item.value}" for item in record.fields))
    if report.requests_left is not None:
        print(f"\nRequests left: {report.requests_left}")
    return report.to_dict()
