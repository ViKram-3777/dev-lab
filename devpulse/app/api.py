"""JSON API."""
import re
import time
from collections import defaultdict, deque

from flask import Blueprint, current_app, jsonify, request

from .github import GitHubError
from .service import get_analysis

bp = Blueprint("api", __name__, url_prefix="/api")
USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")


def _over_limit():
    """Sliding-window limiter per client IP (in-memory; fine for a single process)."""
    hits = current_app.extensions.setdefault("rate_hits", defaultdict(deque))[request.remote_addr]
    now = time.time()
    while hits and now - hits[0] > 60:
        hits.popleft()
    if len(hits) >= current_app.config["RATE_LIMIT_PER_MINUTE"]:
        return True
    hits.append(now)
    return False


@bp.get("/profile/<username>")
def profile(username):
    if not USERNAME_RE.match(username):
        return jsonify(error="Enter a valid GitHub username."), 400
    if _over_limit():
        return jsonify(error="Too many requests. Please slow down.", retry_after=60), 429
    try:
        return jsonify(get_analysis(current_app.extensions["github"], username,
                                    current_app.config["CACHE_TTL_SECONDS"]))
    except GitHubError as exc:
        body = {"error": exc.message}
        if exc.reset_at:
            body["retry_after"] = max(0, int(exc.reset_at - time.time()))
        return jsonify(body), exc.status
