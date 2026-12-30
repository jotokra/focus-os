"""Pomodoro and Body Double focus session lifecycle services."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta

from focus_os.db import Database
from focus_os.models import (
    FocusCheckin,
    FocusSessionCheckinIn,
    FocusSessionCompleteIn,
    FocusSessionOut,
    FocusSessionStart,
)
from focus_os.services.tasks import TaskNotFoundError, utc_now_iso


class SessionNotFoundError(LookupError):
    """Raised when a requested focus session ID does not exist."""


def _parse_checkins(raw_json: str) -> list[FocusCheckin]:
    data = json.loads(raw_json or "[]")
    return [FocusCheckin.model_validate(item) for item in data]


def row_to_session(row: sqlite3.Row) -> FocusSessionOut:
    """Convert a SQLite focus_sessions row into FocusSessionOut."""
    return FocusSessionOut(
        id=str(row["id"]),
        task_id=str(row["task_id"]) if row["task_id"] is not None else None,
        task_title=str(row["task_title"]),
        mode=row["mode"],
        duration_minutes=int(row["duration_minutes"]),
        status=row["status"],
        current_step=str(row["current_step"]),
        checkins=_parse_checkins(str(row["checkins_json"])),
        outcome=str(row["outcome"]),
        started_at=str(row["started_at"]),
        ends_at=str(row["ends_at"]),
        completed_at=str(row["completed_at"]) if row["completed_at"] is not None else None,
    )


def start_session(db: Database, payload: FocusSessionStart) -> FocusSessionOut:
    """Start a new focus session, cleanly cancelling any prior active session."""
    now_dt = datetime.now(UTC)
    started_at = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    ends_at = (now_dt + timedelta(minutes=payload.duration_minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
    session_id = f"focus_{uuid.uuid4().hex[:12]}"
    task_title = payload.task_title.strip()
    current_step = payload.current_step.strip()

    with db.connect() as conn:
        if payload.task_id is not None:
            task_row = conn.execute(
                "SELECT title, first_step FROM tasks WHERE id = ?",
                (payload.task_id,),
            ).fetchone()
            if task_row is None:
                raise TaskNotFoundError(f"Task '{payload.task_id}' not found")
            if not task_title:
                task_title = str(task_row["title"])
            if not current_step:
                current_step = str(task_row["first_step"])

        conn.execute(
            """
            UPDATE focus_sessions
            SET status = 'cancelled', completed_at = ?
            WHERE status = 'active'
            """,
            (started_at,),
        )

        conn.execute(
            """
            INSERT INTO focus_sessions (
                id, task_id, task_title, mode, duration_minutes, status,
                current_step, checkins_json, outcome, started_at, ends_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, 'active', ?, '[]', '', ?, ?, NULL)
            """,
            (
                session_id,
                payload.task_id,
                task_title,
                payload.mode,
                payload.duration_minutes,
                current_step,
                started_at,
                ends_at,
            ),
        )
        row = conn.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
    return row_to_session(row)


def get_active_session(db: Database) -> FocusSessionOut | None:
    """Return the currently active focus session, or None."""
    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM focus_sessions
            WHERE status = 'active'
            ORDER BY started_at DESC, rowid DESC
            LIMIT 1
            """
        ).fetchone()
    return row_to_session(row) if row is not None else None


def get_session(db: Database, session_id: str) -> FocusSessionOut | None:
    """Fetch a focus session by ID, or None if not found."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
    return row_to_session(row) if row is not None else None


def checkin_session(
    db: Database,
    session_id: str,
    payload: FocusSessionCheckinIn,
) -> FocusSessionOut:
    """Append a Body Double / Pomodoro check-in note and advance current_step."""
    now = utc_now_iso()
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            raise SessionNotFoundError(f"Focus session '{session_id}' not found")

        checkins = _parse_checkins(str(row["checkins_json"]))
        next_step = payload.next_step.strip()
        checkins.append(
            FocusCheckin(
                at=now,
                note=payload.note.strip(),
                next_step=next_step,
            )
        )
        current_step = next_step if next_step else str(row["current_step"])
        if payload.step_done and not next_step:
            current_step = ""

        conn.execute(
            """
            UPDATE focus_sessions
            SET checkins_json = ?, current_step = ?
            WHERE id = ?
            """,
            (json.dumps([c.model_dump() for c in checkins]), current_step, session_id),
        )
        updated = conn.execute(
            "SELECT * FROM focus_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    return row_to_session(updated)


def complete_session(
    db: Database,
    session_id: str,
    payload: FocusSessionCompleteIn,
) -> FocusSessionOut:
    """Complete a focus session and optionally mark its linked task as done."""
    now = utc_now_iso()
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            raise SessionNotFoundError(f"Focus session '{session_id}' not found")

        conn.execute(
            """
            UPDATE focus_sessions
            SET status = 'completed', outcome = ?, completed_at = ?
            WHERE id = ?
            """,
            (payload.outcome.strip(), now, session_id),
        )
        if payload.mark_task_done and row["task_id"] is not None:
            conn.execute(
                """
                UPDATE tasks
                SET status = 'done',
                    completed_at = ?,
                    is_top3 = 0,
                    is_quick_win = 0,
                    updated_at = ?
                WHERE id = ?
                """,
                (now, now, str(row["task_id"])),
            )
        updated = conn.execute(
            "SELECT * FROM focus_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    return row_to_session(updated)
