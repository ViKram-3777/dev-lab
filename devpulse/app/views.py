"""HTML pages. Data is fetched by the frontend from the JSON API."""
from flask import Blueprint, render_template

from .service import recent_searches

bp = Blueprint("views", __name__)


@bp.get("/")
def index():
    return render_template("index.html", recent=recent_searches())


@bp.get("/compare")
def compare():
    return render_template("compare.html", recent=recent_searches())
