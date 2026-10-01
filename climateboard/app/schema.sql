CREATE TABLE IF NOT EXISTS report_cache (
    key        TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    fetched_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS geocode_cache (
    query      TEXT PRIMARY KEY COLLATE NOCASE,
    payload    TEXT NOT NULL,
    fetched_at REAL NOT NULL
);
