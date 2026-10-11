"""Run ClimateBoard with built-in sample data instead of calling Open-Meteo.

Useful for demos, screenshots and developing without internet:  python scripts/demo_offline.py
(The sample payloads have exactly the same shape as the real API responses.)
"""
import math
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from tests.fixtures import make_air, make_forecast  # noqa: E402

# name, lat, lon, region, country, base temp C, weather code, feels offset, rain %, US AQI, wind km/h
CITIES = [
    ("Pune", 18.5204, 73.8567, "Maharashtra", "India", 27, 1, 1.5, 10, 62, 12),
    ("Mumbai", 19.076, 72.8777, "Maharashtra", "India", 30, 2, 4, 20, 88, 18),
    ("Delhi", 28.6139, 77.209, "Delhi", "India", 33, 1, 4.5, 0, 178, 14),
    ("Bengaluru", 12.9716, 77.5946, "Karnataka", "India", 24, 3, 0.5, 35, 55, 15),
    ("London", 51.5072, -0.1276, "England", "United Kingdom", 8, 61, -2, 80, 34, 22),
    ("New York", 40.7128, -74.006, "New York", "United States", -1, 73, -3, 70, 41, 26),
    ("Tokyo", 35.6762, 139.6503, "Tokyo", "Japan", 14, 3, -1, 25, 47, 11),
    ("Sydney", -33.8688, 151.2093, "New South Wales", "Australia", 26, 95, 2, 85, 28, 38),
]


class DemoClient:
    """Drop-in replacement for OpenMeteoClient that returns sample data (nearest known city)."""

    def __init__(self):
        self.now = datetime.now().replace(second=0, microsecond=0)

    def _nearest(self, lat, lon):
        return min(CITIES, key=lambda c: math.hypot(c[1] - lat, c[2] - lon))

    def search_places(self, query, count=6):
        q = query.lower()
        return [{"id": i, "name": c[0], "latitude": c[1], "longitude": c[2], "admin1": c[3], "country": c[4],
                 "timezone": "UTC"} for i, c in enumerate(CITIES) if q in c[0].lower()][:count]

    def get_forecast(self, lat, lon):
        _, _, _, _, _, temp, code, feels, rain, _, wind = self._nearest(lat, lon)
        return make_forecast(now=self.now, base_temp=temp, code=code, feels_offset=feels, rain_prob=rain,
                             wind=wind, gust=wind + 14, uv=9 if temp > 30 else 4, hourly_code=code)

    def get_air_quality(self, lat, lon):
        return make_air(now=self.now, aqi=self._nearest(lat, lon)[9])


def create_demo_app():
    return create_app({"OPENMETEO_CLIENT": DemoClient(), "DATABASE": os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instance", "demo.sqlite")})


if __name__ == "__main__":
    create_demo_app().run(debug=True)
