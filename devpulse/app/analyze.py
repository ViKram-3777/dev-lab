"""Turn raw GitHub payloads into the analytics shown in the UI.

Everything here is a pure function (no network, no database) so it is easy to test.
"""
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

ACTIVE_WINDOW_DAYS = 180
ACTIVITY_WINDOW_DAYS = 90
MAX_LANGUAGES = 7
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
EVENT_LABELS = {
    "PushEvent": "Pushes", "PullRequestEvent": "Pull requests", "IssuesEvent": "Issues",
    "IssueCommentEvent": "Comments", "WatchEvent": "Stars given", "CreateEvent": "Branches / tags",
    "ForkEvent": "Forks", "PullRequestReviewEvent": "Reviews", "DeleteEvent": "Deletions",
}


def _parse(timestamp):
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00")) if timestamp else None


def safe_url(value):
    """Allow only http(s) URLs: the profile 'blog' field is user-controlled."""
    if not value or not str(value).strip():
        return None
    value = str(value).strip()
    if "://" not in value:
        # "javascript:alert(1)" has a scheme but no "//": reject it. "example.com:8080" is a host:port: allow it.
        if re.match(r"^[a-z][a-z0-9+.-]*:", value, re.I) and not re.match(r"^[\w.-]+:\d+", value):
            return None
        value = "https://" + value
    parsed = urlparse(value)
    return value if parsed.scheme in ("http", "https") and parsed.hostname else None


def _ratio(repos, predicate):
    return sum(1 for repo in repos if predicate(repo)) / len(repos) if repos else 0


def _languages(own):
    counts, stars = Counter(), Counter()
    for repo in own:
        language = repo.get("language") or "Unspecified"
        counts[language] += 1
        stars[language] += repo.get("stargazers_count", 0)
    ordered = counts.most_common()
    result = [{"language": name, "repos": count, "stars": stars[name]}
              for name, count in ordered[:MAX_LANGUAGES]]
    rest = ordered[MAX_LANGUAGES:]
    if rest:
        result.append({"language": "Other", "repos": sum(c for _, c in rest),
                       "stars": sum(stars[name] for name, _ in rest)})
    return result


def _repos_by_year(own):
    years = Counter(_parse(r["created_at"]).year for r in own if r.get("created_at"))
    if not years:
        return []
    return [{"year": y, "repos": years.get(y, 0)} for y in range(min(years), max(years) + 1)]


def _activity(events, now):
    cutoff = now - timedelta(days=ACTIVITY_WINDOW_DAYS)
    daily, types, weekdays, analyzed = Counter(), Counter(), [0] * 7, 0
    for event in events:
        created = _parse(event.get("created_at"))
        if created is None or created < cutoff:
            continue
        analyzed += 1
        kind = event.get("type", "Unknown")
        types[EVENT_LABELS.get(kind, kind.removesuffix("Event"))] += 1
        weekdays[created.weekday()] += 1
        if kind == "PushEvent":
            payload = event.get("payload") or {}
            commits = payload.get("distinct_size")
            commits = payload.get("size", 1) if commits is None else commits
            daily[created.date().isoformat()] += max(int(commits), 0)
    series = [{"date": (now - timedelta(days=offset)).date().isoformat(),
               "commits": daily.get((now - timedelta(days=offset)).date().isoformat(), 0)}
              for offset in range(29, -1, -1)]
    return {
        "events_analyzed": analyzed,
        "commits_30d": sum(point["commits"] for point in series),
        "daily": series,
        "event_types": [{"type": t, "count": c} for t, c in types.most_common(6)],
        "busiest_day": WEEKDAYS[weekdays.index(max(weekdays))] if analyzed else None,
    }


def _health(user, own, total_stars, now):
    """Transparent 0-100 'portfolio health' score with a per-dimension breakdown."""
    profile_checks = [user.get("name"), user.get("bio"), user.get("location"),
                      safe_url(user.get("blog")) or user.get("company")]
    fresh_cutoff = now - timedelta(days=ACTIVE_WINDOW_DAYS)
    fresh = _ratio(own, lambda r: r.get("pushed_at") and _parse(r["pushed_at"]) >= fresh_cutoff)
    dimensions = [
        ("profile", "Profile completeness", sum(1 for c in profile_checks if c) / 4, 25),
        ("description", "Repos with descriptions", _ratio(own, lambda r: r.get("description")), 15),
        ("topics", "Repos with topics", _ratio(own, lambda r: r.get("topics")), 15),
        ("license", "Repos with a license", _ratio(own, lambda r: r.get("license")), 10),
        ("freshness", "Recently active repos", fresh, 25),
        ("impact", "Community impact (stars)", min(total_stars, 50) / 50, 10),
    ]
    breakdown = [{"key": k, "label": label, "score": round(ratio * 100), "weight": w}
                 for k, label, ratio, w in dimensions]
    score = round(sum(b["score"] * b["weight"] for b in breakdown) / 100)

    n = len(own)
    suggestions = []
    if not n:
        suggestions.append("Publish at least one original repository to showcase your work.")
    else:
        missing = {
            "description": sum(1 for r in own if not r.get("description")),
            "topics": sum(1 for r in own if not r.get("topics")),
            "license": sum(1 for r in own if not r.get("license")),
        }
        if missing["description"]:
            suggestions.append(f"Add a short description to {missing['description']} repositor{'y' if missing['description'] == 1 else 'ies'}.")
        if missing["topics"]:
            suggestions.append(f"Add topics to {missing['topics']} repositor{'y' if missing['topics'] == 1 else 'ies'} so people can discover them.")
        if missing["license"]:
            suggestions.append(f"Add a license to {missing['license']} repositor{'y' if missing['license'] == 1 else 'ies'}.")
        if fresh < 0.5:
            suggestions.append("Most repositories have not been updated in 6 months; keep your best projects maintained.")
    if sum(1 for c in profile_checks if c) < 4:
        suggestions.append("Complete your profile: name, bio, location and a website or company.")
    grade = "Excellent" if score >= 80 else "Good" if score >= 60 else "Fair" if score >= 40 else "Needs work"
    return {"score": score, "grade": grade, "breakdown": breakdown, "suggestions": suggestions[:5]}, fresh


def analyze(user, repos, events, now=None):
    now = now or datetime.now(timezone.utc)
    own = [r for r in repos if not r.get("fork")]
    total_stars = sum(r.get("stargazers_count", 0) for r in own)
    health, fresh_ratio = _health(user, own, total_stars, now)

    top = sorted(own, key=lambda r: (r.get("stargazers_count", 0), r.get("forks_count", 0)), reverse=True)[:6]
    return {
        "profile": {
            "login": user["login"], "name": user.get("name"), "avatar_url": user.get("avatar_url"),
            "html_url": user.get("html_url"), "bio": user.get("bio"), "location": user.get("location"),
            "company": user.get("company"), "blog": safe_url(user.get("blog")),
            "followers": user.get("followers", 0), "following": user.get("following", 0),
            "public_repos": user.get("public_repos", 0),
            "joined": (user.get("created_at") or "")[:10],
        },
        "stats": {
            "original_repos": len(own), "forked_repos": len(repos) - len(own),
            "archived_repos": sum(1 for r in own if r.get("archived")),
            "total_stars": total_stars,
            "total_forks": sum(r.get("forks_count", 0) for r in own),
            "avg_stars": round(total_stars / len(own), 1) if own else 0,
            "active_pct": round(fresh_ratio * 100),
        },
        "languages": _languages(own),
        "repos_by_year": _repos_by_year(own),
        "top_repos": [{
            "name": r["name"], "url": r.get("html_url"), "description": r.get("description"),
            "language": r.get("language"), "stars": r.get("stargazers_count", 0),
            "forks": r.get("forks_count", 0), "topics": (r.get("topics") or [])[:4],
            "pushed_at": (r.get("pushed_at") or "")[:10],
        } for r in top],
        "activity": _activity(events, now),
        "health": health,
    }
