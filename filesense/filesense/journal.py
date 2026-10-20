"""SQLite journal of every run and file operation: powers history, statistics and undo."""
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    mode        TEXT NOT NULL,
    source      TEXT NOT NULL,
    target      TEXT NOT NULL,
    undone      INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS operations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    rule       TEXT,
    action     TEXT NOT NULL,
    src        TEXT NOT NULL,
    dst        TEXT NOT NULL,
    size       INTEGER NOT NULL DEFAULT 0,
    status     TEXT NOT NULL,
    message    TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_operations_run ON operations (run_id);
CREATE INDEX IF NOT EXISTS idx_operations_created ON operations (created_at);
"""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_journal_path():
    return Path.home() / ".filesense" / "journal.sqlite"


class Journal:
    """Short-lived connections per call, so the CLI watcher and the web UI can share one file safely."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA journal_mode = WAL")
        try:
            with db:
                yield db
        finally:
            db.close()

    def start_run(self, mode, source, target):
        with self._connect() as db:
            return db.execute("INSERT INTO runs (started_at, mode, source, target) VALUES (?, ?, ?, ?)",
                              (utc_now(), mode, str(source), str(target))).lastrowid

    def finish_run(self, run_id):
        with self._connect() as db:
            db.execute("UPDATE runs SET finished_at = ? WHERE id = ?", (utc_now(), run_id))

    def add_operation(self, run_id, *, rule, action, src, dst, size, status, message=""):
        with self._connect() as db:
            return db.execute(
                "INSERT INTO operations (run_id, created_at, rule, action, src, dst, size, status, message) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, utc_now(), rule, action, str(src), str(dst), size, status, message)).lastrowid

    def set_operation_status(self, op_id, status, message=""):
        with self._connect() as db:
            db.execute("UPDATE operations SET status = ?, message = ? WHERE id = ?", (status, message, op_id))

    def mark_undone(self, run_id):
        with self._connect() as db:
            db.execute("UPDATE runs SET undone = 1 WHERE id = ?", (run_id,))

    def delete_empty_run(self, run_id):
        """A run that did nothing (e.g. a watcher cycle with no work) leaves no trace."""
        with self._connect() as db:
            db.execute("DELETE FROM runs WHERE id = ? AND NOT EXISTS (SELECT 1 FROM operations WHERE run_id = ?)",
                       (run_id, run_id))

    def get_run(self, run_id):
        with self._connect() as db:
            row = db.execute(RUN_SELECT + " WHERE r.id = ?", (run_id,)).fetchone()
        return dict(row) if row else None

    def last_run(self, include_undone=False):
        with self._connect() as db:
            row = db.execute(RUN_SELECT + ("" if include_undone else " WHERE r.undone = 0")
                             + " ORDER BY r.id DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def runs(self, limit=50):
        with self._connect() as db:
            return [dict(r) for r in db.execute(RUN_SELECT + " ORDER BY r.id DESC LIMIT ?", (limit,))]

    def operations(self, run_id, limit=5000):
        with self._connect() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM operations WHERE run_id = ? ORDER BY id LIMIT ?", (run_id, limit))]

    def stats(self, days=14):
        """Dashboard numbers. Undone operations no longer count as 'organized'."""
        with self._connect() as db:
            totals = db.execute("SELECT COUNT(*) AS files, COALESCE(SUM(size), 0) AS bytes FROM operations "
                                "WHERE status = 'done'").fetchone()
            runs = db.execute("SELECT COUNT(*) AS n FROM runs").fetchone()["n"]
            by_rule = [dict(r) for r in db.execute(
                "SELECT COALESCE(rule, 'unknown') AS rule, COUNT(*) AS files FROM operations "
                "WHERE status = 'done' GROUP BY rule ORDER BY files DESC")]
            per_day = {r["day"]: r["files"] for r in db.execute(
                "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS files FROM operations "
                "WHERE status = 'done' GROUP BY day")}
            failed = db.execute("SELECT COUNT(*) AS n FROM operations WHERE status IN ('failed', 'undo_failed')").fetchone()["n"]
        return {"files": totals["files"], "bytes": totals["bytes"], "runs": runs, "failed": failed,
                "by_rule": by_rule, "per_day": per_day}


RUN_SELECT = (
    "SELECT r.*, "
    "(SELECT COUNT(*) FROM operations o WHERE o.run_id = r.id AND o.status = 'done') AS done, "
    "(SELECT COUNT(*) FROM operations o WHERE o.run_id = r.id AND o.status IN ('failed', 'undo_failed')) AS failed, "
    "(SELECT COALESCE(SUM(size), 0) FROM operations o WHERE o.run_id = r.id AND o.status IN ('done', 'undone')) AS bytes, "
    "(SELECT COUNT(*) FROM operations o WHERE o.run_id = r.id) AS total "
    "FROM runs r"
)
