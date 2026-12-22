from __future__ import annotations

import json


def site_passport_tool(data=None) -> dict:
    from .service import collect_site_passport

    url = data.get("url", "") if isinstance(data, dict) else data if data is not None else input()
    passport = collect_site_passport(url)
    print(json.dumps(passport, ensure_ascii=False, indent=2))
    return passport


__all__ = ["site_passport_tool"]
