from __future__ import annotations

from urllib.parse import quote, quote_plus

from .models import Identity, Pivot

PROFILE_LINKS = (
    ("NameMC", "https://namemc.com/profile/{username}", "profile"),
    ("Crafty", "https://crafty.gg/@{username}", "profile"),
    ("LabyNet", "https://laby.net/@{username}", "profile"),
    ("Plancke (Hypixel)", "https://plancke.io/hypixel/player/stats/{username}", "profile"),
    ("25Karma (Hypixel)", "https://25karma.xyz/player/{username}", "profile"),
    ("minecraft-statistic.net", "https://minecraft-statistic.net/en/player/{username}.html", "profile"),
    ("MCSkinHistory", "https://mcskinhistory.com/player/{username}", "profile"),
)
FORUMS = (
    ("Hypixel forums", "https://hypixel.net/search/?q={query}&t=post"),
    ("SpigotMC", "https://www.spigotmc.org/search/?q={query}&t=post"),
    ("BuiltByBit", "https://builtbybit.com/search/?q={query}"),
)
DORKS = (
    '"{name}" minecraft',
    '"{name}" (ban OR banned OR punishment) minecraft',
    '"{name}" (discord OR "discord.gg")',
    '"{name}" (litebans OR "bans.php" OR "history.php")',
    'intext:"{name}" (site:pastebin.com OR site:ghostbin.com OR site:rentry.co)',
)


def build_pivots(identity: Identity) -> list[Pivot]:
    username = quote(identity.username)
    pivots = [Pivot(label, template.format(username=username), kind) for label, template, kind in PROFILE_LINKS]
    pivots += [Pivot(label, template.format(query=quote_plus(identity.username)), "forum") for label, template in FORUMS]
    for alias in identity.aliases[:4]:
        for template in DORKS:
            query = template.format(name=alias)
            pivots.append(Pivot(f"Search: {query}", f"https://duckduckgo.com/?q={quote_plus(query)}", "dork"))
    if identity.uuid:
        pivots.append(Pivot("Search by UUID", f"https://duckduckgo.com/?q={quote_plus(chr(34) + identity.uuid + chr(34))}", "dork"))
    if identity.offline_uuid:
        pivots.append(Pivot("Search by offline UUID", f"https://duckduckgo.com/?q={quote_plus(chr(34) + identity.offline_uuid + chr(34))}", "dork"))
    return pivots
