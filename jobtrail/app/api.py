"""JSON API: applications (CRUD + drag/drop move), pipeline stats and CSV export."""
import csv
import io
from collections import Counter
from datetime import date, timedelta
from urllib.parse import urlparse

from flask import Blueprint, Response, g, jsonify, request

from .auth import login_required
from .db import get_db

bp = Blueprint("api", __name__, url_prefix="/api")

STATUSES = ["wishlist", "applied", "interview", "offer", "rejected"]
PRIORITIES = ["low", "medium", "high"]
FIELDS = ("id", "company", "role", "location", "job_url", "salary", "priority", "status",
          "notes", "applied_date", "follow_up_date", "position")
FOLLOW_UP_DAYS = 7
MAX_ROWS = 1000
STAGE_RANK = {"applied": 1, "interview": 2, "offer": 3}


def error(message, status=400, fields=None):
    return jsonify(error=message, fields=fields or {}), status


def serialize(row):
    return {key: row[key] for key in FIELDS}


def validate_application(data):
    """Return (clean_data, field_errors)."""
    if not isinstance(data, dict):
        return None, {"body": "Request body must be a JSON object."}
    errors, clean = {}, {}
    for key, label, limit, required in (("company", "Company", 80, True), ("role", "Role", 80, True),
                                        ("location", "Location", 80, False), ("salary", "Salary", 40, False),
                                        ("notes", "Notes", 2000, False)):
        value = str(data.get(key) or "").strip()
        if required and not value:
            errors[key] = f"{label} is required."
        elif len(value) > limit:
            errors[key] = f"{label} must be {limit} characters or fewer."
        clean[key] = value

    url = str(data.get("job_url") or "").strip()
    if url:
        parsed = urlparse(url)
        if len(url) > 300 or parsed.scheme not in ("http", "https") or not parsed.hostname:
            errors["job_url"] = "Enter a valid http(s) link (max 300 characters)."
    clean["job_url"] = url

    for key, allowed, default in (("status", STATUSES, "wishlist"), ("priority", PRIORITIES, "medium")):
        value = data.get(key) or default
        if value not in allowed:
            errors[key] = f"Choose a valid {key}."
        clean[key] = value

    for key, label in (("applied_date", "applied date"), ("follow_up_date", "follow-up date")):
        raw = data.get(key)
        if raw in (None, ""):
            clean[key] = None
            continue
        try:
            clean[key] = date.fromisoformat(str(raw)).isoformat()
        except ValueError:
            errors[key] = f"Enter a valid {label}."
    return clean, errors


def apply_status_rules(values, new_status, today=None):
    """Sensible automation when an application changes column.

    - Reaching applied/interview/offer stamps today as the applied date if it is empty.
    - Moving to 'applied' schedules a follow-up one week out if none is set.
    - Offer/rejected are finished, so any follow-up reminder is cleared.
    """
    today = today or date.today()
    if new_status in STAGE_RANK and not values.get("applied_date"):
        values["applied_date"] = today.isoformat()
    if new_status == "applied" and not values.get("follow_up_date"):
        values["follow_up_date"] = (today + timedelta(days=FOLLOW_UP_DAYS)).isoformat()
    if new_status in ("offer", "rejected"):
        values["follow_up_date"] = None


def _owned(db, app_id):
    return db.execute("SELECT * FROM applications WHERE id = ? AND user_id = ?",
                      (app_id, g.user["id"])).fetchone()


def _next_position(db, status):
    return db.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM applications "
                      "WHERE user_id = ? AND status = ?", (g.user["id"], status)).fetchone()[0]


def _log(db, app_id, old, new):
    db.execute("INSERT INTO status_history (application_id, from_status, to_status) VALUES (?, ?, ?)",
               (app_id, old, new))


@bp.get("/applications")
@login_required
def list_applications():
    rows = get_db().execute("SELECT * FROM applications WHERE user_id = ? "
                            "ORDER BY status, position, id LIMIT ?", (g.user["id"], MAX_ROWS)).fetchall()
    return jsonify(applications=[serialize(r) for r in rows])


@bp.get("/applications/<int:app_id>")
@login_required
def get_application(app_id):
    db = get_db()
    row = _owned(db, app_id)
    if row is None:
        return error("Application not found.", 404)
    history = db.execute("SELECT from_status, to_status, changed_at FROM status_history "
                         "WHERE application_id = ? ORDER BY id", (app_id,)).fetchall()
    return jsonify(**serialize(row), history=[dict(h) for h in history])


@bp.post("/applications")
@login_required
def create_application():
    clean, errors = validate_application(request.get_json(silent=True))
    if errors:
        return error("Please fix the highlighted fields.", 422, errors)
    apply_status_rules(clean, clean["status"])
    db = get_db()
    cursor = db.execute(
        "INSERT INTO applications (user_id, company, role, location, job_url, salary, priority, status, "
        "notes, applied_date, follow_up_date, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (g.user["id"], clean["company"], clean["role"], clean["location"], clean["job_url"], clean["salary"],
         clean["priority"], clean["status"], clean["notes"], clean["applied_date"], clean["follow_up_date"],
         _next_position(db, clean["status"])))
    _log(db, cursor.lastrowid, None, clean["status"])
    db.commit()
    return jsonify(serialize(_owned(db, cursor.lastrowid))), 201


@bp.put("/applications/<int:app_id>")
@login_required
def update_application(app_id):
    db = get_db()
    row = _owned(db, app_id)
    if row is None:
        return error("Application not found.", 404)
    clean, errors = validate_application(request.get_json(silent=True))
    if errors:
        return error("Please fix the highlighted fields.", 422, errors)
    position = row["position"]
    if clean["status"] != row["status"]:
        apply_status_rules(clean, clean["status"])
        position = _next_position(db, clean["status"])
        _log(db, app_id, row["status"], clean["status"])
    db.execute(
        "UPDATE applications SET company=?, role=?, location=?, job_url=?, salary=?, priority=?, status=?, "
        "notes=?, applied_date=?, follow_up_date=?, position=?, updated_at=CURRENT_TIMESTAMP "
        "WHERE id=? AND user_id=?",
        (clean["company"], clean["role"], clean["location"], clean["job_url"], clean["salary"], clean["priority"],
         clean["status"], clean["notes"], clean["applied_date"], clean["follow_up_date"], position,
         app_id, g.user["id"]))
    db.commit()
    return jsonify(serialize(_owned(db, app_id)))


@bp.delete("/applications/<int:app_id>")
@login_required
def delete_application(app_id):
    db = get_db()
    cursor = db.execute("DELETE FROM applications WHERE id = ? AND user_id = ?", (app_id, g.user["id"]))
    db.commit()
    if cursor.rowcount == 0:
        return error("Application not found.", 404)
    return "", 204


@bp.post("/applications/<int:app_id>/move")
@login_required
def move_application(app_id):
    """Drag-and-drop: put the card in `status` at `index` and renumber that column."""
    data = request.get_json(silent=True) or {}
    status, index = data.get("status"), data.get("index")
    if status not in STATUSES or isinstance(index, bool) or not isinstance(index, int):
        return error("Provide a valid status and integer index.", 422)
    db = get_db()
    row = _owned(db, app_id)
    if row is None:
        return error("Application not found.", 404)

    others = [r["id"] for r in db.execute(
        "SELECT id FROM applications WHERE user_id = ? AND status = ? AND id != ? ORDER BY position, id",
        (g.user["id"], status, app_id))]
    others.insert(max(0, min(index, len(others))), app_id)

    if status != row["status"]:
        values = {"applied_date": row["applied_date"], "follow_up_date": row["follow_up_date"]}
        apply_status_rules(values, status)
        db.execute("UPDATE applications SET status=?, applied_date=?, follow_up_date=?, "
                   "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                   (status, values["applied_date"], values["follow_up_date"], app_id))
        _log(db, app_id, row["status"], status)
    db.executemany("UPDATE applications SET position = ? WHERE id = ? AND user_id = ?",
                   [(pos, i, g.user["id"]) for pos, i in enumerate(others)])
    db.commit()
    column = db.execute("SELECT * FROM applications WHERE user_id = ? AND status = ? ORDER BY position, id",
                        (g.user["id"], status)).fetchall()
    return jsonify(applications=[serialize(r) for r in column])


@bp.get("/stats")
@login_required
def stats():
    db, user_id = get_db(), g.user["id"]
    counts = {s: 0 for s in STATUSES}
    for row in db.execute("SELECT status, COUNT(*) AS n FROM applications WHERE user_id = ? GROUP BY status",
                          (user_id,)):
        counts[row["status"]] = row["n"]

    # Funnel: furthest stage each application ever reached (rejected cards keep their earlier stage).
    ranks = [r["rank"] for r in db.execute(
        "SELECT MAX(CASE h.to_status WHEN 'applied' THEN 1 WHEN 'interview' THEN 2 WHEN 'offer' THEN 3 ELSE 0 END) "
        "AS rank FROM applications a JOIN status_history h ON h.application_id = a.id "
        "WHERE a.user_id = ? GROUP BY a.id", (user_id,))]
    funnel = {name: sum(1 for r in ranks if r >= rank) for name, rank in STAGE_RANK.items()}
    rate = lambda part: round(part / funnel["applied"] * 100, 1) if funnel["applied"] else None  # noqa: E731

    today = date.today()
    this_monday = today - timedelta(days=today.weekday())
    weeks = [this_monday - timedelta(weeks=i) for i in range(7, -1, -1)]
    per_week = Counter()
    for row in db.execute("SELECT applied_date FROM applications WHERE user_id = ? AND applied_date >= ?",
                          (user_id, weeks[0].isoformat())):
        applied = date.fromisoformat(row["applied_date"])
        per_week[applied - timedelta(days=applied.weekday())] += 1

    return jsonify(
        total=sum(counts.values()), counts=counts, funnel=funnel,
        interview_rate=rate(funnel["interview"]), offer_rate=rate(funnel["offer"]),
        active=counts["applied"] + counts["interview"],
        weekly=[{"week_start": w.isoformat(), "count": per_week.get(w, 0)} for w in weeks])


def _csv_safe(value):
    """Neutralise spreadsheet formula injection."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@bp.get("/export.csv")
@login_required
def export_csv():
    rows = get_db().execute("SELECT * FROM applications WHERE user_id = ? ORDER BY status, position, id",
                            (g.user["id"],)).fetchall()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    columns = ["company", "role", "status", "priority", "location", "salary", "job_url",
               "applied_date", "follow_up_date", "notes"]
    writer.writerow([c.replace("_", " ").title() for c in columns])
    for row in rows:
        writer.writerow([_csv_safe(str(row[c] or "")) for c in columns])
    return Response(buffer.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=jobtrail-applications.csv"})
