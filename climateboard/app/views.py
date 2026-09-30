"""HTML pages."""
from flask import Blueprint, render_template

bp = Blueprint("views", __name__)

POPULAR_CITIES = [
    {"name": "Pune", "lat": 18.5204, "lon": 73.8567}, {"name": "Mumbai", "lat": 19.076, "lon": 72.8777},
    {"name": "Delhi", "lat": 28.6139, "lon": 77.209}, {"name": "Bengaluru", "lat": 12.9716, "lon": 77.5946},
    {"name": "London", "lat": 51.5072, "lon": -0.1276}, {"name": "New York", "lat": 40.7128, "lon": -74.006},
    {"name": "Tokyo", "lat": 35.6762, "lon": 139.6503}, {"name": "Sydney", "lat": -33.8688, "lon": 151.2093},
]


@bp.app_context_processor
def inject_boot_config():
    return {"boot": {"popular": POPULAR_CITIES}}


@bp.get("/")
def index():
    return render_template("index.html")
