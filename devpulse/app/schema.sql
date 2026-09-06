CREATE TABLE IF NOT EXISTS analysis_cache (
    username   TEXT PRIMARY KEY COLLATE NOCASE,
    payload    TEXT NOT NULL,
    fetched_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS searches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    username    TEXT NOT NULL COLLATE NOCASE,
    searched_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_searches_time ON searches (searched_at);
