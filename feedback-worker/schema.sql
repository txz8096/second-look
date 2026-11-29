-- One row per draft. The report sends the same id when it retries, so a retry updates the row.
CREATE TABLE IF NOT EXISTS feedback (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  section TEXT,
  impact TEXT,
  note TEXT NOT NULL DEFAULT '',
  image_key TEXT,
  image_type TEXT,
  origin TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  digested_at TEXT
);
CREATE INDEX IF NOT EXISTS feedback_undigested ON feedback (digested_at, updated_at);
