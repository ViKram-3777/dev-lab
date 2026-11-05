"""HTML pages."""
from flask import Blueprint, abort, current_app, render_template, session

bp = Blueprint("views", __name__)


@bp.get("/")
def index():
    return render_template("index.html", page="home", limits={"max_mb": current_app.config["MAX_UPLOAD_MB"]})


@bp.get("/d/<dataset_id>")
def workspace(dataset_id):
    row = current_app.extensions["store"].get(session["sid"], dataset_id)
    if row is None:
        abort(404, "Dataset not found. It may have been deleted or expired.")
    return render_template("workspace.html", page="workspace", dataset_id=dataset_id, dataset_name=row["name"])
