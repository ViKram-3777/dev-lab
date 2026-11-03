"""Dataset persistence: metadata in SQLite, cleaned CSV files on disk, small in-memory DataFrame cache.

Datasets belong to the browser session that uploaded them (an unguessable random id kept in a signed cookie),
so visitors never see each other's data.
"""
import json
import re
import threading
import time
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .db import get_db

ID_RE = re.compile(r"^[0-9a-f]{32}$")
SUMMARY_COLUMNS = "id, name, rows, columns, size_bytes, quality, created_at"


def summarize(row):
    return {"id": row["id"], "name": row["name"], "rows": row["rows"], "columns": row["columns"], "size_kb": round(row["size_bytes"] / 1024, 1),
            "quality": row["quality"], "created_at": datetime.fromtimestamp(row["created_at"], timezone.utc).isoformat(timespec="seconds")}


class DatasetStore:
    def __init__(self, directory, *, cache_size=6):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self._cache, self._cache_size, self._lock = OrderedDict(), cache_size, threading.Lock()

    def _path(self, dataset_id):
        if not ID_RE.match(dataset_id):  # never build a path from unvalidated input
            raise ValueError("invalid dataset id")
        return self.directory / f"{dataset_id}.csv"

    # ------------------------------------------------------------------ write
    def create(self, owner, name, ingested, profile, *, max_per_owner=10):
        dataset_id = uuid.uuid4().hex
        df = ingested.df
        path = self._path(dataset_id)
        df.to_csv(path, index=False, date_format="%Y-%m-%d %H:%M:%S")
        meta = {"roles": ingested.roles, "str_columns": ingested.str_columns,
                "dt_columns": [c for c, r in ingested.roles.items() if r == "datetime"], "ingest": ingested.meta}
        db = get_db()
        db.execute("INSERT INTO datasets (id, owner, name, rows, columns, size_bytes, quality, created_at, meta, profile) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (dataset_id, owner, name, len(df), len(df.columns), path.stat().st_size, profile["quality"]["score"], time.time(),
                    json.dumps(meta), json.dumps(profile)))
        db.commit()
        for stale in db.execute("SELECT id FROM datasets WHERE owner = ? ORDER BY created_at DESC LIMIT -1 OFFSET ?", (owner, max_per_owner)).fetchall():
            self.delete(owner, stale["id"])
        return self.get(owner, dataset_id)

    def delete(self, owner, dataset_id):
        if not ID_RE.match(dataset_id):
            return False
        db = get_db()
        deleted = db.execute("DELETE FROM datasets WHERE id = ? AND owner = ?", (dataset_id, owner)).rowcount
        db.commit()
        if deleted:
            self._path(dataset_id).unlink(missing_ok=True)
            with self._lock:
                self._cache.pop(dataset_id, None)
        return bool(deleted)

    def prune(self, max_age_hours):
        """Remove datasets older than the retention period (also removes orphaned files)."""
        db = get_db()
        cutoff = time.time() - max_age_hours * 3600
        for row in db.execute("SELECT id FROM datasets WHERE created_at < ?", (cutoff,)).fetchall():
            self._path(row["id"]).unlink(missing_ok=True)
        db.execute("DELETE FROM datasets WHERE created_at < ?", (cutoff,))
        db.commit()
        known = {r["id"] for r in db.execute("SELECT id FROM datasets")}
        for file in self.directory.glob("*.csv"):
            if file.stem not in known:
                file.unlink(missing_ok=True)

    # ------------------------------------------------------------------- read
    def get(self, owner, dataset_id):
        if not ID_RE.match(dataset_id):
            return None
        return get_db().execute("SELECT * FROM datasets WHERE id = ? AND owner = ?", (dataset_id, owner)).fetchone()

    def list(self, owner):
        return get_db().execute(f"SELECT {SUMMARY_COLUMNS} FROM datasets WHERE owner = ? ORDER BY created_at DESC", (owner,)).fetchall()

    def frame(self, row):
        """-> (DataFrame, roles). Recently used frames are cached; reloading restores the exact inferred types."""
        dataset_id = row["id"]
        meta = json.loads(row["meta"])
        with self._lock:
            if dataset_id in self._cache:
                self._cache.move_to_end(dataset_id)
                return self._cache[dataset_id], meta["roles"]
        df = pd.read_csv(self._path(dataset_id), dtype={c: str for c in meta["str_columns"]}, parse_dates=meta["dt_columns"],
                         keep_default_na=False, na_values=[""])
        with self._lock:
            self._cache[dataset_id] = df
            while len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)
        return df, meta["roles"]
