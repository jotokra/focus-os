"""Phase 0 verification: health endpoint, SQLite V1-V4 tables, and FastMCP mount."""

from __future__ import annotations

from fastapi.testclient import TestClient

from focus_os.db import Database


def test_healthz_returns_ok(client: TestClient) -> None:
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db_ok"] is True
    assert body["vault_exists"] is True
    assert body["mcp_endpoint"] == "/mcp"


def test_schema_creates_all_v1_to_v4_tables(db: Database) -> None:
    expected = {
        "schema_meta",
        "brain_dumps",
        "tasks",
        "focus_sessions",
        "calendar_cache",
        "vault_index",
        "vault_fts",
        "approval_items",
        "intake_media",
        "workflow_runs",
    }
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
        ).fetchall()
    existing = {str(r["name"]) for r in rows}
    assert expected.issubset(existing)
