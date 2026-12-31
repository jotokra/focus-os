"""FastMCP tools and resources for Phase 2 autonomous rituals, email sync, and ADHD Tax Audit."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastmcp import FastMCP

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import EmailMessageIn, EmailSyncRequest, RitualScheduleUpdate
from focus_os.services.rituals import (
    execute_ritual,
    get_latest_briefing,
    sync_emails,
)
from focus_os.services.rituals import get_adhd_tax_report as svc_get_adhd_tax_report
from focus_os.services.rituals import list_ritual_schedules as svc_list_ritual_schedules
from focus_os.services.rituals import list_workflow_runs as svc_list_workflow_runs
from focus_os.services.rituals import (
    queue_next_cancellation_draft as svc_queue_next_cancellation_draft,
)
from focus_os.services.rituals import retry_workflow_run as svc_retry_workflow_run
from focus_os.services.rituals import update_ritual_schedule as svc_update_ritual_schedule


def register_ritual_tools(mcp: FastMCP, db: Database, settings: Settings) -> None:
    """Register Phase 2 ritual, scheduler, email cache, and ADHD Tax MCP tools & resources."""

    @mcp.tool()
    def run_ritual(
        workflow_name: Literal["morning_briefing", "evening_done_list", "adhd_tax_audit"],
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run one of Focus OS's built-in rituals and record the workflow run."""
        return execute_ritual(
            db,
            settings,
            workflow_name,
            trigger_source="mcp",
            params=params,
        ).model_dump()

    @mcp.tool()
    def list_ritual_schedules() -> list[dict[str, Any]]:
        """List all scheduled autonomous rituals and their last/next run state."""
        return [item.model_dump() for item in svc_list_ritual_schedules(db)]

    @mcp.tool()
    def update_ritual_schedule(
        workflow_name: str,
        enabled: bool | None = None,
        cron_expr: str | None = None,
        catchup_window_minutes: int | None = None,
    ) -> dict[str, Any]:
        """Update a ritual's enabled flag, 5-field cron expression, or catch-up window."""
        return svc_update_ritual_schedule(
            db,
            workflow_name,
            RitualScheduleUpdate(
                enabled=enabled,
                cron_expr=cron_expr,
                catchup_window_minutes=catchup_window_minutes,
            ),
        ).model_dump()

    @mcp.tool()
    def list_workflow_runs(
        limit: int = 20,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """List recent ritual workflow run logs with optional status filter."""
        return [
            item.model_dump() for item in svc_list_workflow_runs(db, limit=limit, status=status)
        ]

    @mcp.tool()
    def retry_workflow_run(run_id: str) -> dict[str, Any]:
        """Retry a previous ritual workflow run with an incremented attempt count."""
        return svc_retry_workflow_run(db, settings, run_id).model_dump()

    @mcp.tool()
    def sync_email_messages(
        messages: list[dict[str, Any]],
        replace_folder: Literal["inbox", "sent"] | None = None,
    ) -> dict[str, Any]:
        """Push inbox/sent email metadata into Focus OS cache with promise auto-detection."""
        parsed = [EmailMessageIn.model_validate(item) for item in messages]
        synced = sync_emails(db, EmailSyncRequest(messages=parsed, replace_folder=replace_folder))
        return {"synced": len(synced), "messages": [m.model_dump() for m in synced]}

    @mcp.tool()
    def get_adhd_tax_report() -> dict[str, Any]:
        """Return recurring subscription findings, verified monthly bleed, and uncertain count."""
        return svc_get_adhd_tax_report(db).model_dump()

    @mcp.tool()
    def queue_next_cancellation_draft() -> dict[str, Any] | None:
        """Queue at most one pending A4 cancellation email draft (highest monthly bleed first)."""
        approval = svc_queue_next_cancellation_draft(db)
        return approval.model_dump() if approval is not None else None

    @mcp.resource("focus://briefing/latest")
    def resource_latest_briefing() -> str:
        """JSON snapshot of the latest saved Morning Briefing or Evening Did-Do recap."""
        briefing = get_latest_briefing(db, kind=None)
        if briefing is None:
            return json.dumps({"briefing": None})
        return json.dumps(briefing.model_dump())
