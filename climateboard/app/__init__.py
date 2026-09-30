"""ClimateBoard application factory."""
import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

from . import api, db, views
from .openmeteo import OpenMeteoClient


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        DATABASE=os.path.join(app.instance_path, "climateboard.sqlite"),
        CACHE_TTL_SECONDS=int(os.environ.get("CACHE_TTL_SECONDS", 600)),
        RATE_LIMIT_PER_MINUTE=int(os.environ.get("RATE_LIMIT_PER_MINUTE", 60)),
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    # The upstream client can be injected (tests, offline demos); otherwise use the real one.
    app.extensions["openmeteo"] = app.config.get("OPENMETEO_CLIENT") or OpenMeteoClient()

    db.init_app(app)
    app.register_blueprint(views.bp)
    app.register_blueprint(api.bp)

    @app.errorhandler(404)
    @app.errorhandler(405)
    def handle_http_error(error):
        if request.path.startswith("/api/"):
            return jsonify(error=error.description), error.code
        return render_template("error.html", code=error.code, message=error.description), error.code

    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        # The browser only ever talks to this server, so the policy can be fully locked down.
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
        response.headers["Permissions-Policy"] = "geolocation=(self)"
        return response

    return app
