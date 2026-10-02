"""Cache-aware orchestration around the Open-Meteo client."""
import json
import time

from .db import get_db
from .openmeteo import UpstreamError
from .weather import build_report, normalize_places

GEOCODE_TTL = 24 * 3600


def _cache_get(table, column, key):
    return get_db().execute(f"SELECT payload, fetched_at FROM {table} WHERE {column} = ?", (key,)).fetchone()


def _cache_put(table, column, key, payload, now):
    db = get_db()
    db.execute(f"INSERT INTO {table} ({column}, payload, fetched_at) VALUES (?, ?, ?) "
               f"ON CONFLICT ({column}) DO UPDATE SET payload = excluded.payload, fetched_at = excluded.fetched_at",
               (key, json.dumps(payload), now))
    db.commit()


def search_places(client, query):
    key, now = " ".join(query.lower().split()), time.time()
    row = _cache_get("geocode_cache", "query", key)
    if row and now - row["fetched_at"] < GEOCODE_TTL:
        return json.loads(row["payload"])
    places = normalize_places(client.search_places(query))
    _cache_put("geocode_cache", "query", key, places, now)
    return places


def get_report(client, lat, lon, ttl):
    """Metric report for a location (cached ~1 km grid). Stale data beats an error page."""
    key, now = f"{lat:.2f},{lon:.2f}", time.time()
    row = _cache_get("report_cache", "key", key)
    if row and now - row["fetched_at"] < ttl:
        return json.loads(row["payload"]), {"cached": True, "stale": False, "fetched_at": row["fetched_at"]}
    try:
        forecast = client.get_forecast(lat, lon)
        try:
            air = client.get_air_quality(lat, lon)
        except UpstreamError:
            air = None  # air quality is optional; the weather report still works without it
        report = build_report(forecast, air, {"lat": round(lat, 4), "lon": round(lon, 4)})
    except UpstreamError as exc:
        if row and exc.status in (429, 502):
            return json.loads(row["payload"]), {"cached": True, "stale": True, "fetched_at": row["fetched_at"]}
        raise
    except (KeyError, ValueError, TypeError, IndexError) as exc:
        raise UpstreamError("The weather service sent an unexpected response.") from exc
    _cache_put("report_cache", "key", key, report, now)
    return report, {"cached": False, "stale": False, "fetched_at": now}
