"""HTML pages. Data is loaded by the frontend from the JSON API."""
from flask import Blueprint, g, redirect, render_template, url_for

from .api import PRIORITIES, STATUSES
from .auth import login_required

bp = Blueprint("views", __name__)


@bp.app_context_processor
def inject_boot_config():
    return {"boot": {"statuses": STATUSES, "priorities": PRIORITIES}}


@bp.get("/")
def index():
    return redirect(url_for("views.board" if g.user else "auth.login"))


@bp.get("/board")
@login_required
def board():
    return render_template("board.html")


@bp.get("/insights")
@login_required
def insights():
    return render_template("insights.html")
