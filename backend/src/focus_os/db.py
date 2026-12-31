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
    error_detail TEXT NOT NULL DEFAULT '',
    recovery_hint TEXT NOT NULL DEFAULT '',
    attempt_count INTEGER NOT NULL DEFAULT 1,
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_workflow_runs_name ON workflow_runs(workflow_name, started_at);

CREATE TABLE IF NOT EXISTS ritual_schedules (
    workflow_name TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    cron_expr TEXT NOT NULL,
    catchup_window_minutes INTEGER NOT NULL DEFAULT 180,
    last_slot_key TEXT,
    last_run_id TEXT,
    last_run_at TEXT,
    last_status TEXT,
    last_error TEXT NOT NULL DEFAULT '',
    next_run_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS briefings (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    date TEXT NOT NULL,
    headline TEXT NOT NULL,
    markdown TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    vault_path TEXT,
    degraded_notes_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_briefings_kind_date ON briefings(kind, date, created_at);

CREATE TABLE IF NOT EXISTS email_cache (
    id TEXT PRIMARY KEY,
    folder TEXT NOT NULL DEFAULT 'inbox',
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    snippet TEXT NOT NULL DEFAULT '',
    received_at TEXT NOT NULL,
    is_unread INTEGER NOT NULL DEFAULT 0,
    has_promise INTEGER NOT NULL DEFAULT 0,
    promise_text TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_email_cache_folder_date ON email_cache(folder, received_at);

CREATE TABLE IF NOT EXISTS subscription_findings (
    id TEXT PRIMARY KEY,
    vendor TEXT NOT NULL,
    amount REAL,
    currency TEXT NOT NULL DEFAULT 'EUR',
    cadence TEXT NOT NULL DEFAULT 'monthly',
    monthly_estimate REAL,
    confidence TEXT NOT NULL DEFAULT 'verified',
    evidence_email_id TEXT,
    evidence_subject TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'detected',
    approval_id TEXT REFERENCES approval_items(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_subscription_status
    ON subscription_findings(status, monthly_estimate);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    sender TEXT NOT NULL DEFAULT 'Unknown',
    category TEXT NOT NULL DEFAULT 'General',
    doc_date TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    action_required TEXT NOT NULL DEFAULT '',
    deadline TEXT,
    first_step TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 0.85,
    page_count INTEGER NOT NULL DEFAULT 1,
    ocr_engine TEXT NOT NULL DEFAULT 'none',
    ocr_text TEXT NOT NULL DEFAULT '',
    pdf_path TEXT NOT NULL,
    preview_path TEXT,
    vault_path TEXT,
    task_id TEXT REFERENCES tasks(id) ON DELETE SET NULL,
    approval_id TEXT REFERENCES approval_items(id) ON DELETE SET NULL,
    source TEXT NOT NULL DEFAULT 'upload',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_documents_date_cat ON documents(doc_date, category);

CREATE TABLE IF NOT EXISTS resale_listings (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    brand TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Electronics',
    condition TEXT NOT NULL DEFAULT 'USED_GOOD',
    listing_format TEXT NOT NULL DEFAULT 'AUCTION',
    description TEXT NOT NULL DEFAULT '',
    suggested_price REAL NOT NULL DEFAULT 0.0,
    min_comp_price REAL,
    max_comp_price REAL,
    currency TEXT NOT NULL DEFAULT 'EUR',
    shipping_tier TEXT NOT NULL DEFAULT 'DHL Paket 5kg (6.99 EUR)',
    marketplace TEXT NOT NULL DEFAULT 'EBAY_DE',
    status TEXT NOT NULL DEFAULT 'pending_approval',
    photo_pairs_json TEXT NOT NULL DEFAULT '[]',
    vault_path TEXT,
    approval_id TEXT REFERENCES approval_items(id) ON DELETE SET NULL,
    ebay_sku TEXT,
    ebay_offer_id TEXT,
    ebay_listing_id TEXT,
    ebay_listing_url TEXT,
    publish_error TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'upload',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_resale_status ON resale_listings(status, created_at);
"""


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    """Idempotently add a column to an existing SQLite table (supports V1->V2 upgrades)."""
    cols = {str(r["name"]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


class Database:
    """Thin SQLite WAL manager with deterministic initialization and per-call connections."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def init_schema(self) -> None:
        """Create parent directory and apply idempotent schema migrations."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            _ensure_column(conn, "workflow_runs", "error_detail", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "workflow_runs", "recovery_hint", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "workflow_runs", "attempt_count", "INTEGER NOT NULL DEFAULT 1")
            conn.execute(
                "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('schema_version', '4')"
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
