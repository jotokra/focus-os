"""SQLite WAL database layer and idempotent V1-V4 schema migrations."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS brain_dumps (
    id TEXT PRIMARY KEY,
    raw_text TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'web',
    status TEXT NOT NULL DEFAULT 'triaged',
    summary TEXT NOT NULL DEFAULT '',
    triage_json TEXT NOT NULL DEFAULT '{}',
    vault_path TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'todo',
    is_top3 INTEGER NOT NULL DEFAULT 0,
    is_quick_win INTEGER NOT NULL DEFAULT 0,
    est_minutes INTEGER NOT NULL DEFAULT 15,
    buffer_minutes INTEGER NOT NULL DEFAULT 5,
    first_step TEXT NOT NULL DEFAULT '',
    due_at TEXT,
    source_dump_id TEXT REFERENCES brain_dumps(id) ON DELETE SET NULL,
    vault_path TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_top3 ON tasks(is_top3, status);
CREATE INDEX IF NOT EXISTS idx_tasks_completed_at ON tasks(completed_at);

CREATE TABLE IF NOT EXISTS focus_sessions (
    id TEXT PRIMARY KEY,
    task_id TEXT REFERENCES tasks(id) ON DELETE SET NULL,
    task_title TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT 'pomodoro',
    duration_minutes INTEGER NOT NULL DEFAULT 25,
    status TEXT NOT NULL DEFAULT 'active',
    current_step TEXT NOT NULL DEFAULT '',
    checkins_json TEXT NOT NULL DEFAULT '[]',
    outcome TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_focus_sessions_status ON focus_sessions(status);

CREATE TABLE IF NOT EXISTS calendar_cache (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    start_at TEXT NOT NULL,
    end_at TEXT NOT NULL,
    all_day INTEGER NOT NULL DEFAULT 0,
    location TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual',
    notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_calendar_start ON calendar_cache(start_at);

CREATE TABLE IF NOT EXISTS vault_index (
    rel_path TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    mtime REAL NOT NULL,
    word_count INTEGER NOT NULL DEFAULT 0,
    frontmatter_json TEXT NOT NULL DEFAULT '{}',
    headings_json TEXT NOT NULL DEFAULT '[]',
    excerpt TEXT NOT NULL DEFAULT '',
    embedding_json TEXT NOT NULL DEFAULT '[]',
    indexed_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS vault_fts USING fts5(
    rel_path UNINDEXED,
    title,
    tags,
    body,
    tokenize='porter unicode61'
);

CREATE TABLE IF NOT EXISTS approval_items (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    payload_json TEXT NOT NULL DEFAULT '{}',
    preview_paths_json TEXT NOT NULL DEFAULT '[]',
    decision_notes TEXT NOT NULL DEFAULT '',
    audit_log_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    decided_at TEXT,
    executed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_approvals_status ON approval_items(status, kind);

CREATE TABLE IF NOT EXISTS intake_media (
    id TEXT PRIMARY KEY,
    source_album TEXT NOT NULL,
    external_uuid TEXT NOT NULL UNIQUE,
    batch_id TEXT,
    sha256 TEXT NOT NULL DEFAULT '',
    original_filename TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'discovered',
    result_vault_path TEXT,
    approval_id TEXT REFERENCES approval_items(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workflow_runs (
    id TEXT PRIMARY KEY,
    workflow_name TEXT NOT NULL,
    trigger_source TEXT NOT NULL DEFAULT 'manual',
    status TEXT NOT NULL DEFAULT 'queued',
    params_json TEXT NOT NULL DEFAULT '{}',
    result_json TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL,
    finished_at TEXT
);
"""


class Database:
    """Thin SQLite WAL manager with deterministic initialization and per-call connections."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def init_schema(self) -> None:
        """Create parent directory and apply idempotent schema migrations."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            conn.execute(
                "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('schema_version', '1')"
            )

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured SQLite connection inside a transaction."""
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
