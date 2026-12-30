"""Core FastMCP tools and resources for Focus OS (tasks, focus timer, A4 approvals, dashboards)."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastmcp import FastMCP

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    ApprovalDecisionIn,
    FocusSessionCheckinIn,
    FocusSessionCompleteIn,
    FocusSessionStart,
    TaskCreate,
    TaskUpdate,
)
from focus_os.services.approvals import decide_approval as svc_decide_approval
from focus_os.services.approvals import list_approvals as svc_list_approvals
from focus_os.services.tasks import (
    build_done_list,
    build_today_dashboard,
    complete_task,
    create_task,
    delete_task,
    list_tasks,
    update_task,
)
from focus_os.services.timer import (
    checkin_session,
    complete_session,
    get_active_session,
    start_session,
)


def register_core_tools(mcp: FastMCP, db: Database, settings: Settings) -> None:
    """Register core Focus OS tools and MCP resources."""
    _ = settings

    @mcp.tool()
    def get_today_dashboard(date: str | None = None) -> dict[str, Any]:
        """Return Today's ADHD cockpit snapshot (Top 3, Quick Win, calendar, active timer)."""
        return build_today_dashboard(db, date).model_dump()

    @mcp.tool()
    def get_done_list(date: str | None = None) -> dict[str, Any]:
        """Return the completed-only Done List for a date (never includes open to-dos)."""
        return build_done_list(db, date).model_dump()

    @mcp.tool()
    def manage_task(
        action: Literal[
            "list",
            "create",
            "update",
            "complete",
            "promote_top3",
            "set_quick_win",
            "delete",
        ],
        task_id: str | None = None,
        title: str | None = None,
        notes: str | None = None,
        is_top3: bool | None = None,
        is_quick_win: bool | None = None,
        est_minutes: int | None = None,
        buffer_minutes: int | None = None,
        first_step: str | None = None,
        due_at: str | None = None,
    ) -> dict[str, Any] | list[dict[str, Any]]:
        """Manage tasks while enforcing Top-3 cap, single Quick Win, and realistic buffers."""
        if action == "list":
            return [task.model_dump() for task in list_tasks(db)]

        if action == "create":
            if not title:
                raise ValueError("title is required for action='create'")
            created = create_task(
                db,
                TaskCreate(
                    title=title,
                    notes=notes or "",
                    is_top3=bool(is_top3) if is_top3 is not None else False,
                    is_quick_win=bool(is_quick_win) if is_quick_win is not None else False,
                    est_minutes=est_minutes if est_minutes is not None else 15,
                    buffer_minutes=buffer_minutes if buffer_minutes is not None else 5,
                    first_step=first_step or "",
                    due_at=due_at,
                ),
            )
            return created.model_dump()

        if not task_id:
            raise ValueError(f"task_id is required for action='{action}'")

        if action == "update":
            update_fields: dict[str, Any] = {}
            if title is not None:
                update_fields["title"] = title
            if notes is not None:
                update_fields["notes"] = notes
            if is_top3 is not None:
                update_fields["is_top3"] = is_top3
            if is_quick_win is not None:
                update_fields["is_quick_win"] = is_quick_win
            if est_minutes is not None:
                update_fields["est_minutes"] = est_minutes
            if buffer_minutes is not None:
                update_fields["buffer_minutes"] = buffer_minutes
            if first_step is not None:
                update_fields["first_step"] = first_step
            if due_at is not None:
                update_fields["due_at"] = due_at
            return update_task(db, task_id, TaskUpdate(**update_fields)).model_dump()

        if action == "complete":
            return complete_task(db, task_id).model_dump()

        if action == "promote_top3":
            return update_task(db, task_id, TaskUpdate(is_top3=True)).model_dump()

        if action == "set_quick_win":
            return update_task(db, task_id, TaskUpdate(is_quick_win=True)).model_dump()

        if action == "delete":
            deleted = delete_task(db, task_id)
            if not deleted:
                raise ValueError(f"Task '{task_id}' not found")
            return {"deleted": True, "id": task_id}

        raise ValueError(f"Unsupported task action: {action}")

    @mcp.tool()
    def start_or_checkin_focus(
        action: Literal["start", "active", "checkin", "complete"],
        session_id: str | None = None,
        task_id: str | None = None,
        task_title: str = "",
        mode: Literal["pomodoro", "body_double"] = "pomodoro",
        duration_minutes: int = 25,
        current_step: str = "",
        note: str = "",
        step_done: bool = False,
        next_step: str = "",
        outcome: str = "",
        mark_task_done: bool = False,
    ) -> dict[str, Any] | None:
        """Control Pomodoro / Body Double focus sessions."""
        if action == "active":
            active = get_active_session(db)
            return active.model_dump() if active is not None else None

        if action == "start":
            session = start_session(
                db,
                FocusSessionStart(
                    task_id=task_id,
                    task_title=task_title,
                    mode=mode,
                    duration_minutes=duration_minutes,
                    current_step=current_step,
                ),
            )
            return session.model_dump()

        if not session_id:
            raise ValueError(f"session_id is required for action='{action}'")

        if action == "checkin":
            if not note.strip():
                raise ValueError("note is required for action='checkin'")
            return checkin_session(
                db,
                session_id,
                FocusSessionCheckinIn(
                    note=note,
                    step_done=step_done,
                    next_step=next_step,
                ),
            ).model_dump()

        if action == "complete":
            return complete_session(
                db,
                session_id,
                FocusSessionCompleteIn(
                    outcome=outcome,
                    mark_task_done=mark_task_done,
                ),
            ).model_dump()

        raise ValueError(f"Unsupported focus action: {action}")

    @mcp.tool()
    def list_pending_approvals(kind: str | None = None) -> list[dict[str, Any]]:
        """List pending A4 approval items awaiting explicit human decision."""
        return [item.model_dump() for item in svc_list_approvals(db, status="pending", kind=kind)]

    @mcp.tool()
    def decide_approval(
        approval_id: str,
        decision: Literal["approved", "rejected"],
        notes: str = "",
        edited_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Record an explicit A4 approval/rejection with audit logging (never auto-executes)."""
        return svc_decide_approval(
            db,
            approval_id,
            ApprovalDecisionIn(
                decision=decision,
                notes=notes,
                edited_payload=edited_payload,
            ),
        ).model_dump()

    @mcp.resource("focus://today")
    def resource_today() -> str:
        """JSON snapshot of Today's Focus OS cockpit."""
        return json.dumps(build_today_dashboard(db).model_dump())

    @mcp.resource("focus://done/today")
    def resource_done_today() -> str:
        """JSON snapshot of Today's completed-only Done List."""
        return json.dumps(build_done_list(db).model_dump())
