"""JSON API."""
import io
import os
import re
import secrets
import time
from collections import defaultdict, deque

from flask import Blueprint, Response, abort, current_app, jsonify, request, session

from .charts import ChartError, build_chart
from .ingest import IngestError, ingest_csv
from .profile import build_profile
from .sample import make_sample_csv
from .store import summarize
from .tables import table_page

bp = Blueprint("api", __name__, url_prefix="/api")
ALLOWED_EXTENSIONS = {".csv", ".tsv", ".txt", ".tab"}
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def error(message, status=400):
    return jsonify(error=message), status


@bp.before_request
def guard():
    """CSRF check on every state-changing request, plus a per-IP limiter on the expensive upload endpoints."""
    if request.method != "GET":
        sent = request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(sent.encode(), session["csrf"].encode()):
            return error("Your session expired. Reload the page and try again.", 400)
    if request.method == "POST" and request.endpoint in ("api.upload", "api.sample"):
        hits = current_app.extensions["rate_hits"][request.remote_addr]
        now = time.time()
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= current_app.config["UPLOADS_PER_MINUTE"]:
            return error("Too many uploads. Please wait a minute.", 429)
        hits.append(now)


def _dataset(dataset_id):
    row = current_app.extensions["store"].get(session["sid"], dataset_id)
    if row is None:
        abort(404, "Dataset not found. It may have been deleted or expired.")
    return row


def _analyze_and_store(raw, name):
    cfg = current_app.config
    try:
        ingested = ingest_csv(raw, max_rows=cfg["MAX_ROWS"], max_columns=cfg["MAX_COLUMNS"])
        profile = build_profile(ingested.df, ingested.roles, ingested.meta)
    except IngestError as exc:
        return None, error(str(exc), 422)
    except Exception:  # an unexpected shape of data must never become a 500 page
        current_app.logger.exception("analysis failed for %r", name)
        return None, error("This file could not be analyzed. Check that it is a plain CSV with a header row.", 422)
    row = current_app.extensions["store"].create(session["sid"], name, ingested, profile, max_per_owner=cfg["MAX_DATASETS_PER_USER"])
    return row, None


@bp.post("/datasets")
def upload():
    file = request.files.get("file")
    if file is None or not file.filename:
        return error("Choose a CSV file to upload.")
    name = os.path.basename(file.filename.replace("\\", "/"))[:80]
    if os.path.splitext(name)[1].lower() not in ALLOWED_EXTENSIONS:
        return error("Please upload a .csv, .tsv or .txt file.", 415)
    row, problem = _analyze_and_store(file.read(), name)
    return problem or (jsonify(dataset=summarize(row)), 201)


@bp.post("/datasets/sample")
def sample():
    row, problem = _analyze_and_store(make_sample_csv(), "retail-sales-sample.csv")
    return problem or (jsonify(dataset=summarize(row)), 201)


@bp.get("/datasets")
def list_datasets():
    return jsonify(datasets=[summarize(r) for r in current_app.extensions["store"].list(session["sid"])])


@bp.get("/datasets/<dataset_id>")
def get_dataset(dataset_id):
    import json
    row = _dataset(dataset_id)
    meta = json.loads(row["meta"])
    return jsonify(dataset=summarize(row), profile=json.loads(row["profile"]), roles=meta["roles"])


@bp.delete("/datasets/<dataset_id>")
def delete_dataset(dataset_id):
    if not current_app.extensions["store"].delete(session["sid"], dataset_id):
        return error("Dataset not found.", 404)
    return "", 204


@bp.post("/datasets/<dataset_id>/chart")
def chart(dataset_id):
    df, roles = current_app.extensions["store"].frame(_dataset(dataset_id))
    try:
        return jsonify(build_chart(df, roles, request.get_json(silent=True)))
    except ChartError as exc:
        return error(str(exc), 422)


@bp.get("/datasets/<dataset_id>/rows")
def rows(dataset_id):
    df, roles = current_app.extensions["store"].frame(_dataset(dataset_id))
    return jsonify(table_page(df, roles, page=request.args.get("page", 1, type=int), page_size=request.args.get("page_size", 25, type=int),
                              sort=request.args.get("sort"), direction=request.args.get("dir", "asc"), query=request.args.get("q", "")))


def _attachment(body, filename, mimetype):
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", filename) or "download"
    return Response(body, mimetype=mimetype, headers={"Content-Disposition": f'attachment; filename="{safe}"'})


@bp.get("/datasets/<dataset_id>/download")
def download(dataset_id):
    row = _dataset(dataset_id)
    df, _ = current_app.extensions["store"].frame(row)
    if request.args.get("drop_duplicates") == "1":
        df = df.drop_duplicates()
    out = df.copy()
    for col in out.columns:  # spreadsheet formula injection: neutralise text cells that would be executed by Excel
        if out[col].dtype == object or str(out[col].dtype).startswith("str"):
            out[col] = out[col].map(lambda v: "'" + v if isinstance(v, str) and v.startswith(FORMULA_PREFIXES) else v)
    buffer = io.StringIO()
    out.to_csv(buffer, index=False, date_format="%Y-%m-%d")
    stem = os.path.splitext(row["name"])[0]
    return _attachment(buffer.getvalue(), f"{stem}-clean.csv", "text/csv")


@bp.get("/datasets/<dataset_id>/profile.json")
def profile_download(dataset_id):
    row = _dataset(dataset_id)
    return _attachment(row["profile"], f"{os.path.splitext(row['name'])[0]}-profile.json", "application/json")
