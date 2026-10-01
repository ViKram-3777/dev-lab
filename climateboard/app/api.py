"""JSON API: place search and weather report."""
import math
import re
import time
from collections import defaultdict, deque

from flask import Blueprint, current_app, jsonify, request

from .openmeteo import UpstreamError
from .service import get_report, search_places
from .weather import localize

bp = Blueprint("api", __name__, url_prefix="/api")
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def _error(message, status=400, **extra):
    return jsonify(error=message, **extra), status


@bp.before_request
def limit_requests():
    """Sliding-window limiter per client IP (in-memory; fine for a single process)."""
    hits = current_app.extensions.setdefault("rate_hits", defaultdict(deque))[request.remote_addr]
    now = time.time()
    while hits and now - hits[0] > 60:
        hits.popleft()
    if len(hits) >= current_app.config["RATE_LIMIT_PER_MINUTE"]:
        return _error("Too many requests. Please slow down.", 429, retry_after=60)
    hits.append(now)


def _coordinate(name, low, high):
    try:
        value = float(request.args.get(name, ""))
    except ValueError:
        return None
    return value if math.isfinite(value) and low <= value <= high else None


@bp.get("/search")
def search():
    query = " ".join(request.args.get("q", "").split())
    if not 2 <= len(query) <= 80:
        return _error("Type 2 to 80 characters to search for a place.")
    try:
        return jsonify(results=search_places(current_app.extensions["openmeteo"], query))
    except UpstreamError as exc:
        return _error(exc.message, exc.status)


@bp.get("/report")
def report():
    lat, lon = _coordinate("lat", -90, 90), _coordinate("lon", -180, 180)
    units = request.args.get("units", "metric")
    if lat is None or lon is None:
        return _error("Provide valid lat (-90..90) and lon (-180..180) values.")
    if units not in ("metric", "imperial"):
        return _error("units must be 'metric' or 'imperial'.")
    name = CONTROL_CHARS.sub("", request.args.get("name", "")).strip()[:80] or f"{lat:.2f}, {lon:.2f}"
    try:
        data, meta = get_report(current_app.extensions["openmeteo"], lat, lon, current_app.config["CACHE_TTL_SECONDS"])
    except UpstreamError as exc:
        return _error(exc.message, exc.status)
    result = localize(data, units)
    result["location"]["name"] = name  # display name is per-request, never cached
    result["meta"] = meta
    return jsonify(result)
