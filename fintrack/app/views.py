"""HTML pages. Data is loaded by the frontend from the JSON API."""
from flask import Blueprint, current_app, g, redirect, render_template, url_for

from .api import EXPENSE_CATEGORIES, INCOME_CATEGORIES
from .auth import login_required

bp = Blueprint("views", __name__)


@bp.app_context_processor
def inject_boot_config():
    return {"boot": {
        "currency": current_app.config["CURRENCY"],
        "locale": current_app.config["LOCALE"],
        "categories": {"expense": EXPENSE_CATEGORIES, "income": INCOME_CATEGORIES},
    }}


@bp.get("/")
def index():
    return redirect(url_for("views.dashboard" if g.user else "auth.login"))


@bp.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@bp.get("/transactions")
@login_required
def transactions():
    return render_template("transactions.html")


@bp.get("/budgets")
@login_required
def budgets():
    return render_template("budgets.html")
