"""Core task management, ADHD invariants, Today dashboard, and Done List services."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime

from focus_os.db import Database
from focus_os.models import (
    CalendarEventOut,
    DoneItem,
    DoneListResponse,
    TaskCreate,
    TaskOut,
    TaskStatus,
    TaskUpdate,
    TodayDashboardResponse,
)

MAX_ACTIVE_TOP3 = 3
ACTIVE_STATUSES: tuple[str, ...] = ("todo", "in_progress")


class TaskNotFoundError(LookupError):
    """Raised when a requested task ID does not exist."""


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format (YYYY-MM-DDTHH:MM:SSZ)."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_utc_date() -> str:
    """Return the current UTC date string (YYYY-MM-DD)."""
    return datetime.now(UTC).strftime("%Y-%m-%d")


def _default_first_step(title: str) -> str:
    return f"Spend 2 minutes starting: {title}"


def _row_to_task(row: sqlite3.Row) -> TaskOut:
    est_minutes = int(row["est_minutes"])
    buffer_minutes = int(row["buffer_minutes"])
    return TaskOut(
        id=str(row["id"]),
        title=str(row["title"]),
        notes=str(row["notes"]),
        status=row["status"],
        is_top3=bool(row["is_top3"]),
        is_quick_win=bool(row["is_quick_win"]),
        est_minutes=est_minutes,
        buffer_minutes=buffer_minutes,
        realistic_minutes=est_minutes + buffer_minutes,
        first_step=str(row["first_step"]),
        due_at=str(row["due_at"]) if row["due_at"] is not None else None,
        source_dump_id=str(row["source_dump_id"]) if row["source_dump_id"] is not None else None,
        vault_path=str(row["vault_path"]) if row["vault_path"] is not None else None,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        completed_at=str(row["completed_at"]) if row["completed_at"] is not None else None,
    )


def _row_to_calendar_event(row: sqlite3.Row) -> CalendarEventOut:
    return CalendarEventOut(
        id=str(row["id"]),
        title=str(row["title"]),
        start_at=str(row["start_at"]),
        end_at=str(row["end_at"]),
        all_day=bool(row["all_day"]),
        location=str(row["location"]),
        source=str(row["source"]),
        notes=str(row["notes"]),
        updated_at=str(row["updated_at"]),
    )


def _enforce_top3_cap(
    conn: sqlite3.Connection,
    *,
    exclude_task_id: str | None = None,
    now: str,
) -> None:
    """Demote oldest active Top-3 tasks so adding/promoting one keeps active Top-3 <= 3."""
    if exclude_task_id is None:
        rows = conn.execute(
            """
            SELECT id FROM tasks
            WHERE is_top3 = 1 AND status IN ('todo', 'in_progress')
            ORDER BY updated_at ASC, rowid ASC
            """
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT id FROM tasks
            WHERE is_top3 = 1 AND status IN ('todo', 'in_progress') AND id != ?
            ORDER BY updated_at ASC, rowid ASC
            """,
            (exclude_task_id,),
        ).fetchall()

    max_existing = MAX_ACTIVE_TOP3 - 1
    overflow = len(rows) - max_existing
    if overflow > 0:
        to_demote = [str(row["id"]) for row in rows[:overflow]]
        placeholders = ",".join("?" for _ in to_demote)
        conn.execute(
            f"UPDATE tasks SET is_top3 = 0, updated_at = ? WHERE id IN ({placeholders})",
            [now, *to_demote],
        )


def _clear_other_quick_wins(
    conn: sqlite3.Connection,
    *,
    exclude_task_id: str | None = None,
    now: str,
) -> None:
    """Ensure at most one active task is flagged as the Quick Win."""
    if exclude_task_id is None:
        conn.execute(
            """
            UPDATE tasks
            SET is_quick_win = 0, updated_at = ?
            WHERE is_quick_win = 1 AND status IN ('todo', 'in_progress')
            """,
            (now,),
        )
    else:
        conn.execute(
            """
            UPDATE tasks
            SET is_quick_win = 0, updated_at = ?
            WHERE is_quick_win = 1 AND status IN ('todo', 'in_progress') AND id != ?
            """,
            (now, exclude_task_id),
        )


def list_tasks(
    db: Database,
    *,
    status: str | None = None,
    include_archived: bool = False,
) -> list[TaskOut]:
    """List tasks with optional status filter, excluding archived tasks by default."""
    query = "SELECT * FROM tasks"
    params: list[object] = []
    if status is not None:
        query += " WHERE status = ?"
        params.append(status)
    elif not include_archived:
        query += " WHERE status != 'archived'"
    query += (
        " ORDER BY is_top3 DESC, is_quick_win DESC,"
        " CASE status WHEN 'in_progress' THEN 0 WHEN 'todo' THEN 1"
        " WHEN 'done' THEN 2 ELSE 3 END,"
        " created_at ASC, rowid ASC"
    )
    with db.connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_task(row) for row in rows]


def get_task(db: Database, task_id: str) -> TaskOut | None:
    """Fetch a single task by ID, or None if not found."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row) if row is not None else None


def create_task(db: Database, payload: TaskCreate) -> TaskOut:
    """Create a task enforcing default first_step, Top-3 cap, and single Quick Win."""
    now = utc_now_iso()
    task_id = f"task_{uuid.uuid4().hex[:12]}"
    title = payload.title.strip()
    first_step = payload.first_step.strip() or _default_first_step(title)

    with db.connect() as conn:
        if payload.is_top3:
            _enforce_top3_cap(conn, now=now)
        if payload.is_quick_win:
            _clear_other_quick_wins(conn, now=now)

        conn.execute(
            """
            INSERT INTO tasks (
                id, title, notes, status, is_top3, is_quick_win,
                est_minutes, buffer_minutes, first_step, due_at,
                source_dump_id, vault_path, created_at, updated_at, completed_at
            ) VALUES (?, ?, ?, 'todo', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                task_id,
                title,
                payload.notes,
                int(payload.is_top3),
                int(payload.is_quick_win),
                payload.est_minutes,
                payload.buffer_minutes,
                first_step,
                payload.due_at,
                payload.source_dump_id,
                payload.vault_path,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row)


def update_task(db: Database, task_id: str, payload: TaskUpdate) -> TaskOut:
    """Update a task while preserving ADHD invariants (Top-3 cap, single Quick Win)."""
    now = utc_now_iso()
    fields = payload.model_fields_set

    with db.connect() as conn:
        existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if existing is None:
            raise TaskNotFoundError(f"Task '{task_id}' not found")

        title = payload.title.strip() if payload.title is not None else str(existing["title"])
        notes = payload.notes if payload.notes is not None else str(existing["notes"])
        status: TaskStatus = payload.status if payload.status is not None else existing["status"]
        is_top3 = payload.is_top3 if payload.is_top3 is not None else bool(existing["is_top3"])
        is_quick_win = (
            payload.is_quick_win
            if payload.is_quick_win is not None
            else bool(existing["is_quick_win"])
        )
        est_minutes = (
            payload.est_minutes if payload.est_minutes is not None else int(existing["est_minutes"])
        )
        buffer_minutes = (
            payload.buffer_minutes
            if payload.buffer_minutes is not None
            else int(existing["buffer_minutes"])
        )
        first_step = (
            payload.first_step.strip()
            if payload.first_step is not None
            else str(existing["first_step"])
        )
        due_at = payload.due_at if "due_at" in fields else existing["due_at"]
        completed_at = existing["completed_at"]

        if status == "done":
            is_top3 = False
            is_quick_win = False
            if completed_at is None:
                completed_at = now
        elif status == "archived":
            is_top3 = False
            is_quick_win = False
        else:
            completed_at = None
            if is_top3:
                _enforce_top3_cap(conn, exclude_task_id=task_id, now=now)
            if is_quick_win:
                _clear_other_quick_wins(conn, exclude_task_id=task_id, now=now)

        conn.execute(
            """
            UPDATE tasks SET
                title = ?, notes = ?, status = ?, is_top3 = ?, is_quick_win = ?,
                est_minutes = ?, buffer_minutes = ?, first_step = ?, due_at = ?,
                updated_at = ?, completed_at = ?
            WHERE id = ?
            """,
            (
                title,
                notes,
                status,
                int(is_top3),
                int(is_quick_win),
                est_minutes,
                buffer_minutes,
                first_step,
                due_at,
                now,
                completed_at,
                task_id,
            ),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row)


def complete_task(db: Database, task_id: str) -> TaskOut:
    """Mark a task done, record completed_at, and clear Top-3 / Quick Win flags."""
    now = utc_now_iso()
    with db.connect() as conn:
        existing = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if existing is None:
            raise TaskNotFoundError(f"Task '{task_id}' not found")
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
            (now, now, task_id),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row)


def delete_task(db: Database, task_id: str) -> bool:
    """Delete a task by ID; returns True if deleted, False if not found."""
    with db.connect() as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return cursor.rowcount > 0


def build_done_list(db: Database, target_date: str | None = None) -> DoneListResponse:
    """Return ONLY completed tasks, completed focus sessions, and calendar events for a date."""
    date_str = target_date or today_utc_date()
    items: list[DoneItem] = []

    with db.connect() as conn:
        task_rows = conn.execute(
            """
            SELECT title, completed_at, est_minutes, buffer_minutes
            FROM tasks
            WHERE status = 'done'
              AND completed_at IS NOT NULL
              AND substr(completed_at, 1, 10) = ?
            ORDER BY completed_at DESC
            """,
            (date_str,),
        ).fetchall()
        for row in task_rows:
            realistic = int(row["est_minutes"]) + int(row["buffer_minutes"])
            items.append(
                DoneItem(
                    kind="task",
                    title=str(row["title"]),
                    completed_at=str(row["completed_at"]),
                    detail=f"{realistic} min realistic",
                )
            )

        session_rows = conn.execute(
            """
            SELECT task_title, mode, duration_minutes, outcome, completed_at
            FROM focus_sessions
            WHERE status = 'completed'
              AND completed_at IS NOT NULL
              AND substr(completed_at, 1, 10) = ?
            ORDER BY completed_at DESC
            """,
            (date_str,),
        ).fetchall()
        for row in session_rows:
            mode = str(row["mode"])
            title = str(row["task_title"]) or f"{mode.replace('_', ' ').title()} session"
            detail = str(row["outcome"]) or f"{int(row['duration_minutes'])} min {mode}"
            items.append(
                DoneItem(
                    kind="focus_session",
                    title=title,
                    completed_at=str(row["completed_at"]),
                    detail=detail,
                )
            )

        cal_rows = conn.execute(
            """
            SELECT title, start_at, end_at, location
            FROM calendar_cache
            WHERE substr(start_at, 1, 10) = ?
            ORDER BY end_at DESC, start_at DESC
            """,
            (date_str,),
        ).fetchall()
        for row in cal_rows:
            items.append(
                DoneItem(
                    kind="calendar",
                    title=str(row["title"]),
                    completed_at=str(row["end_at"] or row["start_at"]),
                    detail=str(row["location"] or ""),
                )
            )

    items.sort(key=lambda item: item.completed_at, reverse=True)
    return DoneListResponse(date=date_str, count=len(items), items=items)


def build_today_dashboard(db: Database, target_date: str | None = None) -> TodayDashboardResponse:
    """Assemble the Today cockpit snapshot directly from SQLite tables."""
    from focus_os.services.timer import row_to_session

    date_str = target_date or today_utc_date()

    with db.connect() as conn:
        active_rows = conn.execute(
            """
            SELECT * FROM tasks
            WHERE status IN ('todo', 'in_progress')
            ORDER BY updated_at ASC, rowid ASC
            """
        ).fetchall()
        active_tasks = [_row_to_task(row) for row in active_rows]

        cal_rows = conn.execute(
            """
            SELECT * FROM calendar_cache
            WHERE substr(start_at, 1, 10) <= ?
              AND substr(end_at, 1, 10) >= ?
            ORDER BY all_day DESC, start_at ASC
            """,
            (date_str, date_str),
        ).fetchall()
        calendar = [_row_to_calendar_event(row) for row in cal_rows]

        session_row = conn.execute(
            """
            SELECT * FROM focus_sessions
            WHERE status = 'active'
            ORDER BY started_at DESC, rowid DESC
            LIMIT 1
            """
        ).fetchone()
        active_session = row_to_session(session_row) if session_row is not None else None

        pending_approvals_count = int(
            conn.execute(
                "SELECT COUNT(*) FROM approval_items WHERE status = 'pending'"
            ).fetchone()[0]
        )

    top3 = [task for task in active_tasks if task.is_top3][:MAX_ACTIVE_TOP3]
    top3_ids = {task.id for task in top3}

    explicit_quick_win = next((task for task in active_tasks if task.is_quick_win), None)
    if explicit_quick_win is not None:
        quick_win: TaskOut | None = explicit_quick_win
    elif active_tasks:
        quick_win = min(active_tasks, key=lambda task: (task.est_minutes, task.created_at))
    else:
        quick_win = None

    excluded_ids = set(top3_ids)
    if quick_win is not None:
        excluded_ids.add(quick_win.id)
    other_tasks = [task for task in active_tasks if task.id not in excluded_ids]

    done_today_count = build_done_list(db, date_str).count

    return TodayDashboardResponse(
        date=date_str,
        top3=top3,
        quick_win=quick_win,
        other_tasks=other_tasks,
        calendar=calendar,
        active_session=active_session,
        done_today_count=done_today_count,
        pending_approvals_count=pending_approvals_count,
    )
