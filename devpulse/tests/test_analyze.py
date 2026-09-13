from datetime import datetime, timedelta, timezone

from app.analyze import analyze, safe_url

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def iso(days_ago):
    return (NOW - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")


USER = {"login": "octo", "name": "Octo Cat", "bio": "Builds things", "location": "Pune",
        "blog": "", "company": None, "followers": 12, "following": 3, "public_repos": 4,
        "created_at": "2020-05-01T00:00:00Z", "avatar_url": "https://avatars.githubusercontent.com/u/1",
        "html_url": "https://github.com/octo"}

REPOS = [
    {"name": "a", "fork": False, "language": "Python", "description": "A", "topics": ["flask"],
     "license": {"key": "mit"}, "stargazers_count": 10, "forks_count": 2, "pushed_at": iso(5), "created_at": iso(900)},
    {"name": "b", "fork": False, "language": "JavaScript", "description": None, "topics": [],
     "license": None, "stargazers_count": 0, "forks_count": 0, "pushed_at": iso(400), "created_at": iso(500)},
    {"name": "c", "fork": False, "language": "Python", "description": "C", "topics": [],
     "license": None, "stargazers_count": 5, "forks_count": 1, "pushed_at": iso(20), "created_at": iso(100)},
    {"name": "forked", "fork": True, "language": "Go", "stargazers_count": 999, "pushed_at": iso(1), "created_at": iso(50)},
]

EVENTS = [
    {"type": "PushEvent", "created_at": iso(1), "payload": {"distinct_size": 3, "size": 4}},
    {"type": "PushEvent", "created_at": iso(2), "payload": {"size": 2}},
    {"type": "PullRequestEvent", "created_at": iso(1), "payload": {}},
    {"type": "WatchEvent", "created_at": iso(100), "payload": {}},  # outside the 90-day window
]


def test_stats_ignore_forks():
    result = analyze(USER, REPOS, EVENTS, NOW)
    assert result["stats"]["original_repos"] == 3 and result["stats"]["forked_repos"] == 1
    assert result["stats"]["total_stars"] == 15 and result["stats"]["avg_stars"] == 5.0
    assert result["top_repos"][0]["name"] == "a"


def test_languages_and_years():
    result = analyze(USER, REPOS, EVENTS, NOW)
    assert result["languages"][0] == {"language": "Python", "repos": 2, "stars": 15}
    years = [row["year"] for row in result["repos_by_year"]]
    assert years == list(range(years[0], years[-1] + 1))  # no gaps


def test_language_overflow_is_grouped():
    repos = [{"name": str(i), "fork": False, "language": f"L{i}", "created_at": iso(10)} for i in range(10)]
    langs = analyze(USER, repos, [], NOW)["languages"]
    assert len(langs) == 8 and langs[-1] == {"language": "Other", "repos": 3, "stars": 0}


def test_activity_window_and_commits():
    activity = analyze(USER, REPOS, EVENTS, NOW)["activity"]
    assert activity["events_analyzed"] == 3 and activity["commits_30d"] == 5
    assert len(activity["daily"]) == 30
    assert {row["type"] for row in activity["event_types"]} == {"Pushes", "Pull requests"}


def test_health_score_is_transparent():
    health = analyze(USER, REPOS, EVENTS, NOW)["health"]
    scores = {b["key"]: b["score"] for b in health["breakdown"]}
    assert scores == {"profile": 75, "description": 67, "topics": 33, "license": 33, "freshness": 67, "impact": 30}
    assert health["score"] == 57 and health["grade"] == "Fair"
    assert any("topics" in s for s in health["suggestions"])


def test_empty_account_does_not_crash():
    result = analyze({"login": "empty"}, [], [], NOW)
    assert result["health"]["score"] == 0 and result["languages"] == [] and result["activity"]["busiest_day"] is None
    assert "Publish" in result["health"]["suggestions"][0]


def test_safe_url_blocks_dangerous_schemes():
    assert safe_url("javascript:alert(1)") is None
    assert safe_url("example.com") == "https://example.com"
    assert safe_url("   ") is None and safe_url(None) is None
