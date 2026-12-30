# `db.py` — SQLite WAL & Unified Schema Contract

## Purpose
Manages the single SQLite database (`data/focus_os.db`) using WAL mode, foreign keys enabled, and idempotent schema creation covering V1 through V4 tables.

## Tables Owned
- **V1 Active:** `brain_dumps`, `tasks`, `focus_sessions`, `calendar_cache`, `vault_index`, `vault_fts` (FTS5 virtual table), `approval_items` (`A4` gate), `workflow_runs`.
- **V3–V4 Reserved:** `intake_media` (deduplicates Apple Photos UUIDs for `Inbox-Documents` and `Inbox-eBay`).

## Invariants
- All timestamps are ISO-8601 UTC strings (`YYYY-MM-DDTHH:MM:SSZ`).
- `Database.connect()` opens a short-lived WAL connection per unit of work with `commit`/`rollback` safety so FastAPI threads and FastMCP async handlers never hold conflicting locks.
- `vault_index` + `vault_fts` are strictly rebuildable from `~/Vault/`.
