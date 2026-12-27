from __future__ import annotations

import json
from pathlib import Path


def email_message_tool(data=None) -> dict:
    from .service import analyze_file, analyze_message

    if isinstance(data, dict):
        source, check_dns = data.get("source", ""), bool(data.get("check_dns"))
    else:
        source, check_dns = data if data is not None else input(), False
    is_file = "\n" not in source and len(source) < 1000 and Path(source).is_file()
    report = (analyze_file if is_file else analyze_message)(source, check_dns=check_dns)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


__all__ = ["email_message_tool"]
