"""Local web dashboard (Flask).

Design rules for a tool that can move files:
  * it can only act on folders defined in the config file; a path from the browser is never used
  * every POST needs a CSRF token and every request must carry an expected Host header
    (blocks drive-by requests from other websites and DNS-rebinding against localhost)
  * binds to 127.0.0.1 by default
"""
import secrets
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, render_template, request, session

from ..executor import apply_plan, undo_run
from ..planner import build_plan
from ..rules import find_rule, render_destination
from ..util import human_size, parse_size

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
MAX_PLAN_ROWS = 500


def describe_rule(rule):
    m, parts = rule.match, []
    if m.extensions:
        parts.append("extension: " + ", ".join(m.extensions))
    if m.name_glob:
        parts.append("name like: " + ", ".join(m.name_glob))
    if m.name_regex is not None:
        parts.append(f"name matches /{m.name_regex.pattern}/")
    if m.min_size is not None:
        parts.append(f"size >= {human_size(m.min_size)}")
    if m.max_size is not None:
        parts.append(f"size <= {human_size(m.max_size)}")
    if m.older_than_days is not None:
        parts.append(f"older than {m.older_than_days:g} days")
    return {"name": rule.name, "action": rule.action, "destination": rule.destination,
            "conditions": parts or ["everything else"]}


def plan_to_dict(plan):
    rel = lambda path, base: str(path.relative_to(base)) if base in path.parents else str(path)  # noqa: E731
    todo = plan.actionable
    return {
        "source": str(plan.source), "target": str(plan.target), "summary": plan.summary(),
        "truncated": len(todo) > MAX_PLAN_ROWS,
        "items": [{"file": rel(i.src, plan.source), "rule": i.rule, "action": i.outcome, "destination": rel(i.dst, plan.target),
                   "size": i.size, "note": i.reason} for i in todo[:MAX_PLAN_ROWS]],
    }


def create_app(config, journal, *, allowed_hosts=(), test_config=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=secrets.token_hex(32), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict")
    if test_config:
        app.config.update(test_config)
    hosts = LOOPBACK_HOSTS | {h.lower() for h in allowed_hosts}

    def error(message, status=400):
        return jsonify(error=message), status

    @app.before_request
    def guard():
        host = (urlsplit("//" + request.host).hostname or "").lower()
        if host not in hosts:
            abort(400, "Unexpected Host header. Open the dashboard via http://localhost:<port>.")
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        if request.method == "POST":
            sent = request.headers.get("X-CSRF-Token", "")
            if not secrets.compare_digest(sent.encode(), session["csrf"].encode()):
                abort(400, "Invalid or missing CSRF token. Reload the page and try again.")

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(405)
    def http_error(exc):
        if request.path.startswith("/api/"):
            return error(exc.description, exc.code)
        return render_template("error.html", code=exc.code, message=exc.description), exc.code

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store" if request.path.startswith("/api/") else "no-cache"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
        return response

    # ------------------------------------------------------------------ pages
    for path, template, page in (("/", "dashboard.html", "dashboard"), ("/runs", "runs.html", "runs"),
                                 ("/folders", "folders.html", "folders"), ("/rules", "rules.html", "rules")):
        app.add_url_rule(path, f"page_{page}", lambda template=template, page=page: render_template(template, page=page))

    @app.get("/runs/<int:run_id>")
    def run_page(run_id):
        if journal.get_run(run_id) is None:
            abort(404, "That run does not exist.")
        return render_template("run.html", page="runs", run_id=run_id)

    # -------------------------------------------------------------------- API
    @app.get("/api/stats")
    def stats():
        data = journal.stats()
        from datetime import date, timedelta
        today = date.today()
        # journal days are UTC; good enough for a 14-day activity chart
        days = [(today - timedelta(days=n)).isoformat() for n in range(13, -1, -1)]
        data["per_day"] = [{"day": d, "files": data["per_day"].get(d, 0)} for d in days]
        data["rules"], data["folders"] = len(config.rules), len(config.folders)
        data["recent"] = journal.runs(5)
        return jsonify(data)

    @app.get("/api/runs")
    def runs():
        return jsonify(runs=journal.runs(min(request.args.get("limit", 50, type=int), 200)))

    @app.get("/api/runs/<int:run_id>")
    def run_detail(run_id):
        run = journal.get_run(run_id)
        return jsonify(run=run, operations=journal.operations(run_id)) if run else error("Run not found.", 404)

    @app.post("/api/runs/<int:run_id>/undo")
    def run_undo(run_id):
        try:
            result = undo_run(journal, run_id)
        except LookupError:
            return error("Run not found.", 404)
        except ValueError as exc:
            return error(str(exc), 409)
        return jsonify(undone=result.undone, failed=result.failed, messages=result.messages[:20])

    @app.get("/api/folders")
    def folders():
        return jsonify(folders=[{"name": f.name, "source": str(f.source), "target": str(f.target),
                                 "recursive": f.recursive, "exists": f.source.is_dir()} for f in config.folders])

    def _folder_or_error(name):
        folder = config.folder(name)
        if folder is None:
            return None, error("No such folder in the configuration.", 404)
        if not folder.source.is_dir():
            return None, error(f"Source folder does not exist: {folder.source}", 409)
        return folder, None

    @app.get("/api/folders/<name>/plan")
    def folder_plan(name):
        folder, problem = _folder_or_error(name)
        if problem:
            return problem
        return jsonify(plan_to_dict(build_plan(folder.source, folder.target, config, recursive=folder.recursive)))

    @app.post("/api/folders/<name>/organize")
    def folder_organize(name):
        folder, problem = _folder_or_error(name)
        if problem:
            return problem
        plan = build_plan(folder.source, folder.target, config, recursive=folder.recursive)  # fresh, never a stale preview
        result = apply_plan(plan, journal)
        return jsonify(run_id=result.run_id, done=result.done, failed=result.failed, skipped=result.skipped,
                       bytes=result.bytes, errors=result.errors[:20])

    @app.get("/api/rules")
    def rules():
        return jsonify(rules=[describe_rule(r) for r in config.rules], conflict=config.settings.conflict,
                       min_age_seconds=config.settings.min_age_seconds, ignore=list(config.settings.ignore))

    @app.get("/api/match")
    def match():
        name = request.args.get("name", "").strip()
        if not name or len(name) > 255 or "/" in name or "\\" in name or "\x00" in name:
            return error("Enter a file name (no folders), up to 255 characters.")
        try:
            size = parse_size(request.args.get("size") or "1MB")
            age_days = float(request.args.get("age_days") or 1)
            if age_days < 0 or age_days != age_days:
                raise ValueError("age must be 0 or more")
        except ValueError as exc:
            return error(str(exc))
        rule = find_rule(config.rules, name, size, age_days * 86400)
        if rule is None:
            return jsonify(matched=False)
        import time
        folder = "/".join(render_destination(rule, name, int((time.time() - age_days * 86400) * 1e9)))
        return jsonify(matched=True, rule=rule.name, action=rule.action, destination=f"{folder}/{name}")

    return app
