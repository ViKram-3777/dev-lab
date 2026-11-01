CREATE TABLE IF NOT EXISTS datasets (
    id         TEXT PRIMARY KEY,
    owner      TEXT NOT NULL,
    name       TEXT NOT NULL,
    rows       INTEGER NOT NULL,
    columns    INTEGER NOT NULL,
    size_bytes INTEGER NOT NULL,
    quality    INTEGER NOT NULL,
    created_at REAL NOT NULL,
    meta       TEXT NOT NULL,
    profile    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_datasets_owner ON datasets (owner, created_at);
