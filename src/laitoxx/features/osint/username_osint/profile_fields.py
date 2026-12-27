from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from laitoxx.shared.identifiers import email, handle, web_url

FACTS = (
    "created", "last_seen", "location", "company", "birthday", "language", "rank", "followers", "following", "posts", "email",
)


@dataclass(frozen=True)
class ProfileSchema:
    username: str
    row: str = ""
    account_id: str = "id"
    name: tuple[str, ...] = ()
    bio: str = ""
    avatar: str = ""
    links: tuple[str, ...] = ()
    handles: dict[str, str] = field(default_factory=dict)
    facts: dict[str, str] = field(default_factory=dict)
    required: str = ""


_TWITTER, _GITHUB = "https://twitter.com/{}", "https://github.com/{}"
_MASTODON = ProfileSchema(
    username="username", name=("display_name",), bio="note", avatar="avatar", links=("fields.*.value",),
    facts={"created": "created_at", "last_seen": "last_status_at", "followers": "followers_count", "following": "following_count",
           "posts": "statuses_count"},
)
_FORGE_FACTS = {"created": "created", "location": "location", "followers": "followers_count", "following": "following_count"}

# I describe every public API once: where the account is in the answer and which fields it publishes.
SCHEMAS = {
    "api.github.com": ProfileSchema(
        username="login", name=("name",), bio="bio", avatar="avatar_url", links=("blog",), handles={"twitter_username": _TWITTER},
        facts={"created": "created_at", "last_seen": "updated_at", "location": "location", "company": "company",
               "followers": "followers", "following": "following", "posts": "public_repos", "email": "email"},
    ),
    "gitlab.com": ProfileSchema(username="username", row="*", name=("name",), bio="bio", avatar="avatar_url", links=("website_url",),
                                facts={"email": "public_email", "location": "location"}),
    "www.reddit.com": ProfileSchema(username="name", row="data", bio="subreddit.public_description", avatar="icon_img",
                                    facts={"created": "created_utc"}),
    "api.chess.com": ProfileSchema(
        username="username", account_id="player_id", name=("name",), avatar="avatar", links=("twitch_url", "streaming_platforms.*.channel_url"),
        facts={"created": "joined", "last_seen": "last_online", "location": "location", "followers": "followers", "rank": "title"},
    ),
    "lichess.org": ProfileSchema(
        username="username", name=("profile.realName",), bio="profile.bio", links=("profile.links",),
        facts={"created": "createdAt", "last_seen": "seenAt", "location": "profile.location", "rank": "title"},
    ),
    "hacker-news.firebaseio.com": ProfileSchema(username="id", bio="about", facts={"created": "created"}),
    "keybase.io": ProfileSchema(
        username="basics.username", row="them.*", name=("profile.full_name",), bio="profile.bio", links=("proofs_summary.all.*.service_url",),
        facts={"created": "basics.ctime", "location": "profile.location"},
    ),
    "codeforces.com": ProfileSchema(
        username="handle", row="result.*", account_id="", name=("firstName", "lastName"), avatar="titlePhoto",
        facts={"created": "registrationTimeSeconds", "last_seen": "lastOnlineTimeSeconds", "location": "city,country",
               "company": "organization", "followers": "friendOfCount", "rank": "rank"},
    ),
    "www.codewars.com": ProfileSchema(username="username", name=("name",), facts={"company": "clan", "rank": "ranks.overall.name"}),
    "dev.to": ProfileSchema(
        username="username", name=("name",), bio="summary", avatar="profile_image", links=("website_url",),
        handles={"twitter_username": _TWITTER, "github_username": _GITHUB}, facts={"created": "joined_at", "location": "location"},
    ),
    "hub.docker.com": ProfileSchema(
        username="username|orgname", name=("full_name",), avatar="gravatar_url", links=("profile_url",),
        facts={"created": "date_joined", "location": "location", "company": "company"},
    ),
    "api.scratch.mit.edu": ProfileSchema(username="username", bio="profile.bio", avatar="profile.images.90x90",
                                         facts={"created": "history.joined", "location": "profile.country"}),
    "public.api.bsky.app": ProfileSchema(
        username="handle", account_id="did", name=("displayName",), bio="description", avatar="avatar",
        facts={"created": "createdAt", "followers": "followersCount", "following": "followsCount", "posts": "postsCount"},
    ),
    "codeberg.org": ProfileSchema(username="login", name=("full_name",), bio="description", avatar="avatar_url", links=("website",),
                                  facts=_FORGE_FACTS),
    "gravatar.com": ProfileSchema(
        username="preferredUsername", row="entry.*", account_id="hash", name=("displayName",), bio="aboutMe", avatar="thumbnailUrl",
        links=("accounts.*.url", "urls.*.value"),
        facts={"location": "currentLocation", "company": "company", "rank": "job_title", "email": "emails.*.value"},
    ),
    "www.duolingo.com": ProfileSchema(username="username", row="users.*", name=("name",), bio="bio",
                                      facts={"created": "creationDate", "language": "learningLanguage"}),
    "api.mixcloud.com": ProfileSchema(
        username="username", account_id="", name=("name",), bio="biog", avatar="pictures.large",
        facts={"created": "created_time", "location": "city,country", "followers": "follower_count", "following": "following_count",
               "posts": "cloudcast_count"},
    ),
    "www.speedrun.com": ProfileSchema(
        username="names.international", row="data.*", avatar="assets.image.uri", links=("twitch.uri", "youtube.uri", "twitter.uri"),
        facts={"created": "signup", "location": "location.region.names.international|location.country.names.international"},
    ),
    "www.wattpad.com": ProfileSchema(
        username="username", account_id="", name=("name",), bio="description", avatar="avatar", links=("website",),
        facts={"created": "createDate", "last_seen": "modifyDate", "location": "location",
               "followers": "numFollowers", "following": "numFollowing", "posts": "numStoriesPublished"},
    ),
    "en.wikipedia.org": ProfileSchema(username="name", row="query.users.*", account_id="userid", required="userid",
                                      facts={"created": "registration", "posts": "editcount"}),
    "habr.com": ProfileSchema(
        username="alias", account_id="", name=("fullname",), avatar="avatarUrl",
        facts={"created": "registerDateTime", "last_seen": "lastActivityDateTime", "location": "location.country.title",
               "company": "workplace.*.title", "birthday": "birthday", "rank": "speciality", "followers": "followStats.followersCount",
               "following": "followStats.followCount", "posts": "counterStats.postCount"},
    ),
    **{host: _MASTODON for host in ("mastodon.social", "mastodon.online", "mastodon.cloud", "mastodon.xyz")},
}


def values(data: Any, path: str) -> list:
    found = [data]
    for key in filter(None, path.split(".")):
        if key == "*":
            found = [item for value in found if isinstance(value, list) for item in value[:50]]
        else:
            found = [value[key] for value in found if isinstance(value, dict) and value.get(key) not in (None, "")]
    return found


def _first(data: Any, paths: str) -> Any:
    return next((value for path in paths.split("|") for value in values(data, path) if not isinstance(value, (dict, list))), "")


def plain(value: Any, limit: int = 200) -> str:
    # I drop control and direction marks, because profile text is written by strangers and shown next to our own words.
    text = html.unescape(re.sub(r"<[^<>]{0,2000}>", " ", html.unescape(str(value))))
    text = "".join(char if char.isprintable() else " " for char in text)
    return " ".join(text.split())[:limit]


def moment(value: Any) -> str:
    text = str(value).strip()
    if re.fullmatch(r"\d{9,13}(?:\.\d+)?", text):
        number = float(text)
        try:
            return datetime.fromtimestamp(number / 1000 if number > 1e11 else number, UTC).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return ""
    match = re.match(r"(\d{4}-\d{2}-\d{2})(?:$|[T ])", text)
    if match:
        return "" if match.group(1) < "1900" else match.group(1)
    try:
        return datetime.strptime(text, "%b %d, %Y").date().isoformat()
    except ValueError:
        return ""


def _fact(name: str, data: Any, path: str) -> str:
    if name in {"created", "last_seen", "birthday"}:
        return moment(_first(data, path))
    if name == "email":
        address = email(str(_first(data, path)))
        return "" if "noreply" in address else address
    if "," in path:
        return ", ".join(filter(None, (plain(_first(data, part), 80) for part in path.split(","))))
    value = _first(data, path)
    if name in {"followers", "following", "posts"}:
        return str(int(value)) if isinstance(value, (int, float)) and not isinstance(value, bool) else ""
    return plain(value, 120)


def _links(data: Any, schema: ProfileSchema) -> list[str]:
    result = []
    for path in schema.links:
        for value in values(data, path):
            for part in re.findall(r"https?://[^\s\"'<>]+", str(value)) or [f"https://{value}" if "." in str(value) else ""]:
                result.append(web_url(part))
    for path, template in schema.handles.items():
        name = str(_first(data, path)).removeprefix("@")
        if re.fullmatch(r"[\w.-]{1,40}", name):
            result.append(web_url(template.format(name)))
    return sorted({link for link in result if link})


def same_account(observed: Any, target: str) -> bool:
    name = str(observed).replace(" ", "_")
    return handle(name) == target or handle(name.removesuffix(".bsky.social")) == target


def read_public_api(body: str, page_url: str, username: str) -> dict | None:
    # I return None when the answer is not a known API, and an empty result when the API does not know the account.
    schema = SCHEMAS.get((urlsplit(page_url).hostname or "").casefold())
    if schema is None:
        return None
    try:
        data = json.loads(body)
    except (ValueError, TypeError, RecursionError):
        return None
    target = handle(username)
    rows = [row for row in values(data, schema.row) if isinstance(row, dict) and same_account(_first(row, schema.username), target)]
    if not target or len(rows) != 1 or (schema.required and not _first(rows[0], schema.required)):
        return {}
    row = rows[0]
    avatar = str(_first(row, schema.avatar)) if schema.avatar else ""
    facts = {name: _fact(name, row, path) for name, path in schema.facts.items()}
    return {
        "observed_username": str(_first(row, schema.username)),
        "account_id": str(_first(row, schema.account_id)) if schema.account_id else "",
        "display_name": " ".join(filter(None, (plain(_first(row, path)) for path in schema.name))),
        "bio": plain(_first(row, schema.bio), 2000) if schema.bio else "",
        "profile_links": _links(row, schema),
        "identity_avatar_url": web_url(f"https:{avatar}" if avatar.startswith("//") else avatar),
        "profile_facts": {name: facts[name] for name in FACTS if facts.get(name)},
        "profile_evidence": [f"Exact public API username at {page_url}"],
    }


def linked_data_facts(page: dict, subject: dict) -> dict[str, str]:
    paths = {
        "created": "dateCreated", "location": "homeLocation.name|homeLocation|address.addressLocality|address",
        "company": "worksFor.name|worksFor.*.name", "birthday": "birthDate", "rank": "jobTitle",
    }
    facts = {name: _fact(name, {**page, **subject}, path) for name, path in paths.items()}
    actions = {"FollowAction": "followers", "WriteAction": "posts", "CreateAction": "posts"}
    counters = subject.get("interactionStatistic") or subject.get("agentInteractionStatistic") or []
    for item in (counters if isinstance(counters, list) else [counters])[:10]:
        if isinstance(item, dict):
            kind = item.get("interactionType")
            kind = str(kind.get("@type") if isinstance(kind, dict) else kind).rpartition("/")[2]
            count = item.get("userInteractionCount")
            if kind in actions and str(count).isdigit():
                facts[actions[kind]] = str(count)
    return {name: facts[name] for name in FACTS if facts.get(name)}
