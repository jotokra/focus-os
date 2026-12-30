"""A4 human-in-the-loop approval queue with immutable audit logging."""

from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from focus_os.db import Database
from focus_os.models import ApprovalCreate, ApprovalDecisionIn, ApprovalOut
from focus_os.services.tasks import utc_now_iso


class ApprovalNotFoundError(LookupError):
    """Raised when an approval item ID does not exist."""


class ApprovalAlreadyDecidedError(RuntimeError):
    """Raised when attempting to decide an approval item that is no longer pending."""


def _row_to_approval(row: sqlite3.Row) -> ApprovalOut:
    return ApprovalOut(
        id=str(row["id"]),
        kind=row["kind"],
        title=str(row["title"]),
        summary=str(row["summary"]),
        status=row["status"],
        payload=json.loads(str(row["payload_json"] or "{}")),
        preview_paths=json.loads(str(row["preview_paths_json"] or "[]")),
        decision_notes=str(row["decision_notes"]),
        audit_log=json.loads(str(row["audit_log_json"] or "[]")),
        created_at=str(row["created_at"]),
        decided_at=str(row["decided_at"]) if row["decided_at"] is not None else None,
        executed_at=str(row["executed_at"]) if row["executed_at"] is not None else None,
    )


def list_approvals(
    db: Database,
    *,
    status: str | None = None,
    kind: str | None = None,
) -> list[ApprovalOut]:
    """List approval items filtered by optional status and/or kind."""
    clauses: list[str] = []
    params: list[object] = []
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    if kind is not None:
        clauses.append("kind = ?")
        params.append(kind)

    query = "SELECT * FROM approval_items"
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created_at DESC, rowid DESC"

    with db.connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_approval(row) for row in rows]


def get_approval(db: Database, approval_id: str) -> ApprovalOut | None:
    """Fetch a single approval item by ID, or None if not found."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM approval_items WHERE id = ?", (approval_id,)).fetchone()
    return _row_to_approval(row) if row is not None else None


def create_approval(db: Database, payload: ApprovalCreate) -> ApprovalOut:
    """Enqueue a pending A4 approval item with an initial creation audit entry."""
    now = utc_now_iso()
    approval_id = f"appr_{uuid.uuid4().hex[:12]}"
    audit_log: list[dict[str, Any]] = [
        {
            "at": now,
            "action": "created",
            "kind": payload.kind,
            "notes": "",
        }
    ]
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO approval_items (
                id, kind, title, summary, status,
                payload_json, preview_paths_json, decision_notes,
                audit_log_json, created_at, decided_at, executed_at
            ) VALUES (?, ?, ?, ?, 'pending', ?, ?, '', ?, ?, NULL, NULL)
            """,
            (
                approval_id,
                payload.kind,
                payload.title.strip(),
                payload.summary.strip(),
                json.dumps(payload.payload),
                json.dumps(payload.preview_paths),
                json.dumps(audit_log),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM approval_items WHERE id = ?", (approval_id,)).fetchone()
    return _row_to_approval(row)


def decide_approval(
    db: Database,
    approval_id: str,
    payload: ApprovalDecisionIn,
) -> ApprovalOut:
    """Record an explicit approve/reject decision without auto-executing external effects."""
    now = utc_now_iso()
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM approval_items WHERE id = ?", (approval_id,)).fetchone()
        if row is None:
            raise ApprovalNotFoundError(f"Approval '{approval_id}' not found")
        current_status = str(row["status"])
        if current_status != "pending":
            raise ApprovalAlreadyDecidedError(
                f"Approval '{approval_id}' already decided with status '{current_status}'"
            )

        audit_log: list[dict[str, Any]] = json.loads(str(row["audit_log_json"] or "[]"))
        audit_log.append(
            {
                "at": now,
                "action": payload.decision,
                "previous_status": current_status,
                "notes": payload.notes.strip(),
                "payload_edited": payload.edited_payload is not None,
            }
        )
        payload_json = (
            json.dumps(payload.edited_payload)
            if payload.edited_payload is not None
            else str(row["payload_json"])
        )
        conn.execute(
            """
            UPDATE approval_items
            SET status = ?,
                payload_json = ?,
                decision_notes = ?,
                audit_log_json = ?,
                decided_at = ?
            WHERE id = ?
            """,
            (
                payload.decision,
                payload_json,
                payload.notes.strip(),
                json.dumps(audit_log),
                now,
                approval_id,
            ),
        )
        updated = conn.execute(
            "SELECT * FROM approval_items WHERE id = ?", (approval_id,)
        ).fetchone()
    return _row_to_approval(updated)
