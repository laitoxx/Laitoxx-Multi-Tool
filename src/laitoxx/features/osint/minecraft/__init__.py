from __future__ import annotations

from .models import MODULES, MinecraftReport
from .service import MinecraftOptions, MinecraftSearchService, minecraft_search


def minecraft_nickname_tool(query: str | None = None) -> None:
    query = (query or input("Minecraft nickname or UUID: ")).strip()
    report = MinecraftSearchService().search(query)
    identity = report.identity
    if identity is None:
        print(f"[x] {query}: no identity resolved")
        return
    print("┌─[ Identity ]───")
    print(f"  - Username      {identity.username}")
    print(f"  - UUID          {identity.uuid or 'not premium'}")
    print(f"  - Offline UUID  {identity.offline_uuid}")
    print(f"  - Aliases       {', '.join(identity.aliases)}")
    print(f"├─[ Servers ({len(report.servers)}) ]───")
    for record in report.servers[:40]:
        print(f"  [{record.alias}] {record.name}  {record.address}  last {record.last_seen}  {record.hours_played} h")
    print(f"├─[ Profiles ({len(report.profiles)}) ]───")
    for hit in report.profiles:
        print(f"  [+] {hit.site}: {hit.url}")
    print(f"└─── {len(report.sanctions)} sanction record(s), {len(report.correlations)} correlation(s)")


__all__ = ["MODULES", "MinecraftOptions", "MinecraftReport", "MinecraftSearchService", "minecraft_nickname_tool", "minecraft_search"]
