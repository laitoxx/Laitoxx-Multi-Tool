from __future__ import annotations

from .models import SiteEntry

_PUBLIC_API_PROBES = {
    "github": "https://api.github.com/users/{username}",
    "gitlab": "https://gitlab.com/api/v4/users?username={username}",
    "reddit": "https://www.reddit.com/user/{username}/about.json",
    "chess": "https://api.chess.com/pub/player/{username}",
    "lichess": "https://lichess.org/api/user/{username}",
    "hackernews": "https://hacker-news.firebaseio.com/v0/user/{username}.json",
    "keybase": "https://keybase.io/_/api/1.0/user/lookup.json?usernames={username}&fields=basics,profile,proofs_summary",
    "codeforces": "https://codeforces.com/api/user.info?handles={username}",
    "codewars": "https://www.codewars.com/api/v1/users/{username}",
    "dev community": "https://dev.to/api/users/by_username?url={username}",
    "docker hub": "https://hub.docker.com/v2/users/{username}",
    "scratch": "https://api.scratch.mit.edu/users/{username}",
    "bluesky": "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={username}.bsky.social",
    "mastodon.social": "https://mastodon.social/api/v1/accounts/lookup?acct={username}",
    "mastodon.online": "https://mastodon.online/api/v1/accounts/lookup?acct={username}",
    "codeberg.org": "https://codeberg.org/api/v1/users/{username}",
    "gravatar": "https://gravatar.com/{username}.json",
    "duolingo": "https://www.duolingo.com/2017-06-30/users?username={username}",
    "mixcloud": "https://api.mixcloud.com/{username}/",
    "speedrun.com": "https://www.speedrun.com/api/v1/users?lookup={username}",
    "wattpad": "https://www.wattpad.com/api/v3/users/{username}",
    "wikipedia": "https://en.wikipedia.org/w/api.php?action=query&list=users&ususers={username}&usprop=registration|editcount&format=json",
    "habr": "https://habr.com/kek/v2/users/{username}/card",
}


def apply_public_api_adapter(site: SiteEntry) -> SiteEntry:


    probe = _PUBLIC_API_PROBES.get(site.name.casefold())
    if probe is None:
        return site
    site.url_probe = probe
    site.engine = "public_api"
    site.headers = {
        **site.headers,
        "Accept": "application/json",
        # I name the program openly, because Wikipedia and Codeberg refuse scripts that pretend to be browsers.
        "User-Agent": "Laitoxx/1.0 (public profile lookup)",
    }
    return site
