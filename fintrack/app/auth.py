"""Registration, login/logout, session loading and CSRF protection."""
import functools
import re
import secrets
import sqlite3

from flask import (Blueprint, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db

bp = Blueprint("auth", __name__)
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,24}$")


@bp.before_app_request
def load_user_and_check_csrf():
    user_id = session.get("user_id")
    g.user = None
    if user_id:
        g.user = get_db().execute(
            "SELECT id, username FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        token = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        if not secrets.compare_digest(token, session["csrf"]):
            abort(400, "Your session expired. Refresh the page and try again.")


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify(error="Authentication required"), 401
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def _start_session(user_id):
    session.clear()  # prevents session fixation
    session["user_id"] = user_id
    session["csrf"] = secrets.token_hex(16)


@bp.route("/register", methods=("GET", "POST"))
def register():
    if g.user:
        return redirect(url_for("views.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        error = None
        if not USERNAME_RE.match(username):
            error = "Username must be 3-24 characters: letters, numbers or underscore."
        elif len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            error = "Password needs at least 8 characters, including a letter and a number."
        elif password != request.form.get("confirm", ""):
            error = "Passwords do not match."
        if error is None:
            db = get_db()
            try:
                cursor = db.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                db.commit()
            except sqlite3.IntegrityError:
                error = "That username is already taken."
            else:
                _start_session(cursor.lastrowid)
                return redirect(url_for("views.dashboard"))
        flash(error, "error")
    return render_template("register.html", form=request.form)


@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user:
        return redirect(url_for("views.dashboard"))
    if request.method == "POST":
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (request.form.get("username", "").strip(),)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            _start_session(user["id"])
            return redirect(url_for("views.dashboard"))
        flash("Incorrect username or password.", "error")  # deliberately generic
    return render_template("login.html", form=request.form)


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
