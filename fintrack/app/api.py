"""JSON API: transactions, budgets, monthly summary and CSV export."""
import csv
import io
import re
from datetime import date

from flask import Blueprint, Response, g, jsonify, request

from .auth import login_required
from .db import get_db

bp = Blueprint("api", __name__, url_prefix="/api")

EXPENSE_CATEGORIES = ["Food", "Rent", "Transport", "Utilities", "Health", "Education",
                      "Shopping", "Entertainment", "Other"]
INCOME_CATEGORIES = ["Salary", "Freelance", "Investments", "Gift", "Other Income"]
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MAX_AMOUNT = 1_000_000_000


def error(message, status=400, fields=None):
    return jsonify(error=message, fields=fields or {}), status


def current_month():
    return date.today().strftime("%Y-%m")


def shift_month(year_month, delta):
    """Return 'YYYY-MM' moved by `delta` months (negative = past)."""
    index = int(year_month[:4]) * 12 + int(year_month[5:]) - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def validate_transaction(data):
    """Return (clean_data, field_errors)."""
    if not isinstance(data, dict):
        return None, {"body": "Request body must be a JSON object."}
    errors, clean = {}, {}

    tx_type = data.get("type")
    if tx_type not in ("income", "expense"):
        errors["type"] = "Type must be income or expense."
    clean["type"] = tx_type

    try:
        amount = round(float(data.get("amount")), 2)
        if not 0 < amount <= MAX_AMOUNT:  # also rejects NaN
            raise ValueError
        clean["amount"] = amount
    except (TypeError, ValueError):
        errors["amount"] = "Enter an amount greater than 0."

    allowed = INCOME_CATEGORIES if tx_type == "income" else EXPENSE_CATEGORIES
    clean["category"] = data.get("category")
    if clean["category"] not in allowed:
        errors["category"] = "Choose a valid category."

    description = str(data.get("description") or "").strip()
    if len(description) > 120:
        errors["description"] = "Keep the description under 120 characters."
    clean["description"] = description

    try:
        clean["date"] = date.fromisoformat(str(data.get("date"))).isoformat()
    except ValueError:
        errors["date"] = "Enter a valid date."
    return clean, errors


def _serialize(row):
    return {key: row[key] for key in ("id", "type", "amount", "category", "description", "date")}


# ---------------------------------------------------------------- transactions
@bp.get("/transactions")
@login_required
def list_transactions():
    clauses, params = ["user_id = ?"], [g.user["id"]]
    month = request.args.get("month")
    if month and month != "all":
        if not MONTH_RE.match(month):
            return error("Invalid month. Use YYYY-MM.")
        clauses.append("strftime('%Y-%m', date) = ?")
        params.append(month)
    if request.args.get("type") in ("income", "expense"):
        clauses.append("type = ?")
        params.append(request.args["type"])
    search = request.args.get("q", "").strip()
    if search:
        clauses.append("(description LIKE ? OR category LIKE ?)")
        params += [f"%{search}%"] * 2
    rows = get_db().execute(
        "SELECT id, type, amount, category, description, date FROM transactions "
        f"WHERE {' AND '.join(clauses)} ORDER BY date DESC, id DESC LIMIT 500", params
    ).fetchall()
    return jsonify(transactions=[_serialize(r) for r in rows])


@bp.post("/transactions")
@login_required
def create_transaction():
    clean, errors = validate_transaction(request.get_json(silent=True))
    if errors:
        return error("Please fix the highlighted fields.", 422, errors)
    db = get_db()
    cursor = db.execute(
        "INSERT INTO transactions (user_id, type, amount, category, description, date) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (g.user["id"], clean["type"], clean["amount"], clean["category"],
         clean["description"], clean["date"]),
    )
    db.commit()
    return jsonify(id=cursor.lastrowid, **clean), 201


@bp.put("/transactions/<int:tx_id>")
@login_required
def update_transaction(tx_id):
    clean, errors = validate_transaction(request.get_json(silent=True))
    if errors:
        return error("Please fix the highlighted fields.", 422, errors)
    db = get_db()
    cursor = db.execute(
        "UPDATE transactions SET type=?, amount=?, category=?, description=?, date=? "
        "WHERE id=? AND user_id=?",
        (clean["type"], clean["amount"], clean["category"], clean["description"],
         clean["date"], tx_id, g.user["id"]),
    )
    db.commit()
    if cursor.rowcount == 0:
        return error("Transaction not found.", 404)
    return jsonify(id=tx_id, **clean)


@bp.delete("/transactions/<int:tx_id>")
@login_required
def delete_transaction(tx_id):
    db = get_db()
    cursor = db.execute("DELETE FROM transactions WHERE id=? AND user_id=?", (tx_id, g.user["id"]))
    db.commit()
    if cursor.rowcount == 0:
        return error("Transaction not found.", 404)
    return "", 204


# --------------------------------------------------------------------- budgets
@bp.post("/budgets")
@login_required
def upsert_budget():
    data = request.get_json(silent=True) or {}
    errors = {}
    if data.get("category") not in EXPENSE_CATEGORIES:
        errors["category"] = "Choose a valid expense category."
    try:
        limit = round(float(data.get("limit")), 2)
        if not 0 < limit <= MAX_AMOUNT:
            raise ValueError
    except (TypeError, ValueError):
        errors["limit"] = "Enter a monthly limit greater than 0."
    if errors:
        return error("Please fix the highlighted fields.", 422, errors)
    db = get_db()
    db.execute(
        "INSERT INTO budgets (user_id, category, monthly_limit) VALUES (?, ?, ?) "
        "ON CONFLICT (user_id, category) DO UPDATE SET monthly_limit = excluded.monthly_limit",
        (g.user["id"], data["category"], limit),
    )
    db.commit()
    return jsonify(category=data["category"], limit=limit), 201


@bp.delete("/budgets/<int:budget_id>")
@login_required
def delete_budget(budget_id):
    db = get_db()
    cursor = db.execute("DELETE FROM budgets WHERE id=? AND user_id=?", (budget_id, g.user["id"]))
    db.commit()
    if cursor.rowcount == 0:
        return error("Budget not found.", 404)
    return "", 204


# --------------------------------------------------------------------- summary
@bp.get("/summary")
@login_required
def summary():
    month = request.args.get("month", current_month())
    if not MONTH_RE.match(month):
        return error("Invalid month. Use YYYY-MM.")
    db, user_id = get_db(), g.user["id"]

    totals = {r["type"]: r["total"] for r in db.execute(
        "SELECT type, ROUND(SUM(amount), 2) AS total FROM transactions "
        "WHERE user_id = ? AND strftime('%Y-%m', date) = ? GROUP BY type", (user_id, month))}
    income, expense = totals.get("income", 0), totals.get("expense", 0)

    by_category = [dict(r) for r in db.execute(
        "SELECT category, ROUND(SUM(amount), 2) AS total FROM transactions "
        "WHERE user_id = ? AND type = 'expense' AND strftime('%Y-%m', date) = ? "
        "GROUP BY category ORDER BY total DESC", (user_id, month))]

    months = [shift_month(month, offset) for offset in range(-5, 1)]
    trend_rows = {(r["m"], r["type"]): r["total"] for r in db.execute(
        "SELECT strftime('%Y-%m', date) AS m, type, ROUND(SUM(amount), 2) AS total "
        "FROM transactions WHERE user_id = ? AND strftime('%Y-%m', date) BETWEEN ? AND ? "
        "GROUP BY m, type", (user_id, months[0], months[-1]))}
    trend = [{"month": m, "income": trend_rows.get((m, "income"), 0),
              "expense": trend_rows.get((m, "expense"), 0)} for m in months]

    spent = {row["category"]: row["total"] for row in by_category}
    budgets = [{"id": r["id"], "category": r["category"], "limit": r["monthly_limit"],
                "spent": spent.get(r["category"], 0)} for r in db.execute(
        "SELECT id, category, monthly_limit FROM budgets WHERE user_id = ? ORDER BY category",
        (user_id,))]

    return jsonify(
        month=month, income=income, expense=expense, balance=round(income - expense, 2),
        savings_rate=round((income - expense) / income * 100, 1) if income else None,
        by_category=by_category, trend=trend, budgets=budgets,
    )


# ---------------------------------------------------------------------- export
def _csv_safe(value):
    """Neutralise spreadsheet formula injection."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@bp.get("/export.csv")
@login_required
def export_csv():
    month = request.args.get("month", "all")
    if month != "all" and not MONTH_RE.match(month):
        return error("Invalid month. Use YYYY-MM.")
    clauses, params = ["user_id = ?"], [g.user["id"]]
    if month != "all":
        clauses.append("strftime('%Y-%m', date) = ?")
        params.append(month)
    rows = get_db().execute(
        f"SELECT date, type, category, description, amount FROM transactions "
        f"WHERE {' AND '.join(clauses)} ORDER BY date, id", params).fetchall()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Date", "Type", "Category", "Description", "Amount"])
    for r in rows:
        writer.writerow([r["date"], r["type"], r["category"], _csv_safe(r["description"]), f"{r['amount']:.2f}"])
    return Response(buffer.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": f"attachment; filename=fintrack-{month}.csv"})
