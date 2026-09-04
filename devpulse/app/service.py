"""Orchestration: cache-aware analysis + search history."""
import json
import time

from .analyze import analyze
from .db import get_db
from .github import GitHubError

HISTORY_DAYS = 30


def _load(row, stale):
    data = json.loads(row["payload"])
    data["meta"] = {"cached": True, "stale": stale, "fetched_at": row["fetched_at"]}
    return data


def record_search(login):
    db, now = get_db(), time.time()
    db.execute("INSERT INTO searches (username, searched_at) VALUES (?, ?)", (login, now))
    db.execute("DELETE FROM searches WHERE searched_at < ?", (now - HISTORY_DAYS * 86400,))
    db.commit()


def recent_searches(limit=8):
    rows = get_db().execute(
        "SELECT username, MAX(searched_at) AS last FROM searches "
        "GROUP BY username ORDER BY last DESC LIMIT ?", (limit,)).fetchall()
    return [row["username"] for row in rows]


def get_analysis(client, username, ttl):
    db, now = get_db(), time.time()
    row = db.execute("SELECT payload, fetched_at FROM analysis_cache WHERE username = ?",
                     (username,)).fetchone()
    if row and now - row["fetched_at"] < ttl:
        data = _load(row, stale=False)
    else:
        try:
            user = client.get_user(username)
            result = analyze(user, client.get_repos(username), client.get_events(username))
        except GitHubError as exc:
            if row and exc.status in (429, 502):  # better stale data than an error page
                data = _load(row, stale=True)
                record_search(data["profile"]["login"])
                return data
            raise
        db.execute("INSERT INTO analysis_cache (username, payload, fetched_at) VALUES (?, ?, ?) "
                   "ON CONFLICT (username) DO UPDATE SET payload = excluded.payload, "
                   "fetched_at = excluded.fetched_at", (username, json.dumps(result), now))
        db.commit()
        data = {**result, "meta": {"cached": False, "stale": False, "fetched_at": now}}
    record_search(data["profile"]["login"])
    return data
