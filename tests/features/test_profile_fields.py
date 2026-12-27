from __future__ import annotations

import json

import pytest

from laitoxx.app.reporting import data_report
from laitoxx.core.localization.i18n import TRANSLATIONS
from laitoxx.features.osint.username_osint.checker import UsernameChecker
from laitoxx.features.osint.username_osint.checker_inference import API_MATCH
from laitoxx.features.osint.username_osint.models import CheckResult, SiteEntry
from laitoxx.features.osint.username_osint.portrait_generator import DigitalPortrait
from laitoxx.features.osint.username_osint.profile_evidence import extract_profile_evidence
from laitoxx.features.osint.username_osint.profile_fields import FACTS, SCHEMAS, moment, plain, read_public_api
from laitoxx.features.osint.username_osint.provider_adapters import _PUBLIC_API_PROBES, apply_public_api_adapter
from laitoxx.shared.reports import render_html

SAMPLES = [
    ("https://lichess.org/api/user/ann", {"id": "ann", "username": "Ann", "createdAt": 1290415680000, "count": {"all": 12},
                                          "profile": {"bio": "Hi", "links": "https://a.test/x\nhttps://b.test"}},
     {"created": "2010-11-22"}, ["https://a.test/x", "https://b.test/"]),
    ("https://codeforces.com/api/user.info?handles=ann",
     {"status": "OK", "result": [{"handle": "ann", "city": "Gomel", "country": "Belarus", "firstName": "Ann", "lastName": "Example",
                                  "registrationTimeSeconds": 1265987288}]},
     {"created": "2010-02-12", "location": "Gomel, Belarus"}, []),
    ("https://keybase.io/_/api/1.0/user/lookup.json",
     {"them": [{"id": "1", "basics": {"username": "ann", "ctime": 1391653108}, "profile": {"location": "Maine"},
                "proofs_summary": {"all": [{"service_url": "https://twitter.com/ann_x"}]}}]},
     {"created": "2014-02-06", "location": "Maine"}, ["https://twitter.com/ann_x"]),
    ("https://dev.to/api/users/by_username?url=ann", {"id": 1, "username": "ann", "joined_at": "Dec 27, 2015", "github_username": "annhub"},
     {"created": "2015-12-27"}, ["https://github.com/annhub"]),
    ("https://habr.com/kek/v2/users/ann/card", {"alias": "Ann", "birthday": "1987-12-19", "workplace": [{"title": "Example"}],
                                                "followStats": {"followersCount": 0}},
     {"birthday": "1987-12-19", "company": "Example", "followers": "0"}, []),
    ("https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile", {"did": "did:1", "handle": "ann.bsky.social", "followersCount": 5},
     {"followers": "5"}, []),
]


@pytest.mark.parametrize(("url", "answer", "facts", "links"), SAMPLES)
def test_public_answers(url, answer, facts, links):
    result = read_public_api(json.dumps(answer), url, "ann")
    assert result["profile_facts"] == facts and result["profile_links"] == links
    assert read_public_api(json.dumps(answer), url, "joann") == {}


def test_answers_without_an_account():
    page = "https://en.wikipedia.org/w/api.php?list=users"
    assert read_public_api('{"query":{"users":[{"name":"Ann","missing":""}]}}', page, "ann") == {}
    known = read_public_api('{"query":{"users":[{"userid":4,"name":"Ann Lee","registration":"2001-03-27T20:47:31Z"}]}}', page, "Ann_Lee")
    assert known["profile_facts"] == {"created": "2001-03-27"}
    assert read_public_api("null", "https://hacker-news.firebaseio.com/v0/user/a.json", "ann") == {}
    assert read_public_api("<html>", "https://lichess.org/api/user/ann", "ann") is None
    assert read_public_api("{}", "https://unknown.test/", "ann") is None


def test_foreign_text_is_cleaned():
    assert plain("&lt;b&gt;Hi&lt;/b&gt;\u202e there\x00<script>x</script>") == "Hi there x"
    assert moment("0001-01-01T00:00:00Z") == moment("soon") == moment("99999999999999") == ""
    row = {"login": "ann", "id": 2, "email": "ann@noreply.codeberg.org", "blog": "javascript:alert(1)", "twitter_username": "a/../b", "public_repos": True}
    result = read_public_api(json.dumps(row), "https://api.github.com/users/ann", "ann")
    assert result["profile_facts"] == {} and result["profile_links"] == []


def test_every_probe_has_a_schema():
    for name, probe in _PUBLIC_API_PROBES.items():
        assert probe.split("/")[2] in SCHEMAS, name
        site = apply_public_api_adapter(SiteEntry(name=name.upper(), url_template="https://x.test/{username}", category="other"))
        assert site.engine == "public_api"
    assert all(name in FACTS for schema in SCHEMAS.values() for name in schema.facts)
    assert all(f"uo_fact_{name}" in catalog for name in FACTS for catalog in TRANSLATIONS.values())


@pytest.mark.parametrize(("status", "body", "verdict"), [
    (200, '{"username":"ann","profile":{"bio":"page not found, access denied"}}', ("found", API_MATCH)),
    (404, '{"error":"Not found"}', ("not_found", "The public API does not know this username")),
    (403, "<html>", ("waf_blocked", "The public API refused the request")),
    (418, "{}", ("error", "The public API answered with status 418")),
    (200, "<html>", None),
])
def test_verdict_uses_the_structured_answer(status, body, verdict):
    site = SiteEntry(name="Lichess", url_template="https://lichess.org/@/{username}", category="gaming", engine="public_api")
    checker = UsernameChecker([site])
    facts = {"site": site, "status_code": status, "body": body, "final_url": "https://lichess.org/api/user/ann", "username": "ann"}
    assert checker._public_api_verdict(facts) == verdict
    site.engine = None
    assert checker._public_api_verdict(facts) is None


def test_linked_data_gives_facts_only_for_the_exact_profile():
    person = {"@type": "Person", "url": "https://site.test/ann", "name": "Ann", "jobTitle": "Editor", "address": {"addressLocality": "Oslo"},
              "interactionStatistic": [{"interactionType": "https://schema.org/FollowAction", "userInteractionCount": 7}]}
    body = f'<script type="application/ld+json">{json.dumps({"@type": "ProfilePage", "dateCreated": "2019-05-01T00:00:00Z", "mainEntity": person})}</script>'
    page = extract_profile_evidence(body, "https://site.test/ann", "https://site.test/ann", "ann", "Site")
    assert page["profile_facts"] == {"created": "2019-05-01", "location": "Oslo", "rank": "Editor", "followers": "7"}
    assert extract_profile_evidence(body, "https://site.test/bob", "https://site.test/bob", "bob", "Site")["profile_facts"] == {}


def test_portrait_and_report_show_profile_data():
    result = CheckResult("Lichess", "https://lichess.org/@/ann", status="confirmed", confidence=1.0,
                         profile_facts={"created": "2010-11-22"}, profile_links=["https://a.test/"])
    text = DigitalPortrait("ann", [result]).to_text()
    assert "created: 2010-11-22; link: https://a.test/" in text
    row = {"site": "Lichess", "url": result.url, "status": "confirmed", "category": "gaming", "confidence": 100,
           "profile_facts": result.profile_facts, "profile_links": result.profile_links}
    markup = render_html(data_report("username_osint", {"username": "ann", "results": [row]}))
    assert "2010-11-22" in markup and "Linked accounts" in markup
