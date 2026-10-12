"""Open-Meteo-shaped sample payloads (same field names/shapes as the real API) for tests and demos."""
import math
from datetime import datetime, timedelta

NOW = datetime(2026, 12, 3, 14, 15)


def _hours(now, days):
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return [midnight + timedelta(hours=h) for h in range(days * 24)]


def make_forecast(now=NOW, base_temp=24.0, code=1, feels_offset=1.5, rain_prob=10, wind=12.0, gust=22.0, uv=5.0,
                  hourly_code=None, hourly_feels=None):
    hours = _hours(now, 7)
    fmt = lambda d: d.strftime("%Y-%m-%dT%H:%M")  # noqa: E731
    wave = lambda hour: math.sin((hour - 9) / 24 * 2 * math.pi)  # noqa: E731
    # Daily temperature wave anchored so the hour we are in equals `base_temp` (current and hourly agree).
    temps = [round(base_temp + 6 * (wave(h.hour) - wave(now.hour)), 1) for h in hours]
    is_day = [1 if 6 <= h.hour < 18 else 0 for h in hours]
    days = [now.replace(hour=0, minute=0) + timedelta(days=i) for i in range(7)]
    return {
        "latitude": 18.52, "longitude": 73.86, "timezone": "Asia/Kolkata", "utc_offset_seconds": 19800,
        "current": {"time": fmt(now), "interval": 900, "temperature_2m": base_temp, "relative_humidity_2m": 48,
                    "apparent_temperature": base_temp + feels_offset, "is_day": 1 if 6 <= now.hour < 18 else 0,
                    "precipitation": 0.0, "weather_code": code, "cloud_cover": 20, "pressure_msl": 1013.2,
                    "wind_speed_10m": wind, "wind_direction_10m": 250, "wind_gusts_10m": gust, "uv_index": uv},
        "hourly": {"time": [fmt(h) for h in hours], "temperature_2m": temps,
                   "apparent_temperature": hourly_feels or [t + feels_offset for t in temps],
                   "precipitation_probability": [rain_prob] * len(hours),
                   "weather_code": [hourly_code if hourly_code is not None else code] * len(hours), "is_day": is_day},
        "daily": {"time": [d.strftime("%Y-%m-%d") for d in days], "weather_code": [code] * 7,
                  # daily extremes come from the hourly curve (plus a slow drift) so the two always agree
                  "temperature_2m_max": [round(max(temps[i * 24:(i + 1) * 24]) + i * 0.4, 1) for i in range(7)],
                  "temperature_2m_min": [round(min(temps[i * 24:(i + 1) * 24]) + i * 0.2, 1) for i in range(7)],
                  "sunrise": [d.strftime("%Y-%m-%dT06:52") for d in days], "sunset": [d.strftime("%Y-%m-%dT17:58") for d in days],
                  "uv_index_max": [uv] * 7, "precipitation_sum": [0.0] * 7,
                  "precipitation_probability_max": [rain_prob] * 7, "wind_speed_10m_max": [wind + 6] * 7},
    }


def make_air(now=NOW, aqi=42):
    hours = _hours(now, 2)
    return {"timezone": "Asia/Kolkata",
            "current": {"time": now.strftime("%Y-%m-%dT%H:%M"), "us_aqi": aqi, "pm10": 31.0, "pm2_5": 14.2,
                        "carbon_monoxide": 280.0, "nitrogen_dioxide": 18.5, "sulphur_dioxide": 6.1, "ozone": 62.0},
            "hourly": {"time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
                       "us_aqi": [aqi + (h.hour % 6) * 3 for h in hours]}}


def make_places():
    return [{"id": 1259229, "name": "Pune", "latitude": 18.51957, "longitude": 73.85535, "country": "India",
             "country_code": "IN", "admin1": "Maharashtra", "timezone": "Asia/Kolkata"},
            {"id": 2, "name": "Pune", "latitude": 38.9, "longitude": 22.1, "country": "Greece", "admin1": "Pune"}]
