"""CSV Insight Studio application factory."""
import os
import secrets
import uuid
from collections import defaultdict, deque
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session

from . import api, db, views
from .store import DatasetStore


def _secret_key(instance_path):
    """Env var wins; otherwise generate once and persist, so restarts don't orphan users' datasets."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(instance_path, "secret_key")
    if not os.path.exists(path):
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            handle.write(secrets.token_hex(32))
    return open(path).read().strip()


def create_app(test_config=None, instance_path=None):
    load_dotenv()
    app = Flask(__name__, instance_path=instance_path, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    max_mb = int(os.environ.get("MAX_UPLOAD_MB", 10))
    app.config.from_mapping(
        SECRET_KEY=(test_config or {}).get("SECRET_KEY") or _secret_key(app.instance_path), DATABASE=os.path.join(app.instance_path, "studio.sqlite"),
        UPLOAD_DIR=os.path.join(app.instance_path, "datasets"), MAX_UPLOAD_MB=max_mb, MAX_CONTENT_LENGTH=max_mb * 1024 * 1024,
        MAX_ROWS=int(os.environ.get("MAX_ROWS", 200_000)), MAX_COLUMNS=int(os.environ.get("MAX_COLUMNS", 200)),
        DATASET_TTL_HOURS=int(os.environ.get("DATASET_TTL_HOURS", 72)), MAX_DATASETS_PER_USER=int(os.environ.get("MAX_DATASETS_PER_USER", 10)),
        UPLOADS_PER_MINUTE=int(os.environ.get("UPLOADS_PER_MINUTE", 30)),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    app.extensions["store"] = DatasetStore(app.config["UPLOAD_DIR"])
    app.extensions["rate_hits"] = defaultdict(deque)
    with app.app_context():
        app.extensions["store"].prune(app.config["DATASET_TTL_HOURS"])
    app.register_blueprint(views.bp)
    app.register_blueprint(api.bp)

    @app.before_request
    def start_session():
        session.permanent = True
        session.setdefault("sid", uuid.uuid4().hex)
        session.setdefault("csrf", secrets.token_hex(16))

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(413)
    def http_error(exc):
        message = f"That file is too large (the limit is {app.config['MAX_UPLOAD_MB']} MB)." if exc.code == 413 else exc.description
        if request.path.startswith("/api/"):
            return jsonify(error=message), exc.code
        return render_template("error.html", code=exc.code, message=message, page=""), exc.code

    @app.errorhandler(500)
    def server_error(_exc):
        message = "Something went wrong on our side. Please try again."
        return (jsonify(error=message), 500) if request.path.startswith("/api/") else (render_template("error.html", code=500, message=message, page=""), 500)

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    return app
