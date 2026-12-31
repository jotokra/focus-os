"""FastAPI routers for Phase 2 autonomous rituals, briefings, ADHD Tax Audit, and email cache."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, HTTPException, Query, status

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    AdhdTaxReportOut,
    ApprovalOut,
    BriefingOut,
    EmailFolder,
    EmailMessageOut,
    EmailSyncRequest,
    NotifyResultOut,
    RitualScheduleOut,
    RitualScheduleUpdate,
    SubscriptionFindingOut,
    WorkflowRunOut,
)
from focus_os.services.notifications import NotificationService
from focus_os.services.rituals import (
    SubscriptionFindingNotFoundError,
    UnknownRitualError,
    WorkflowRunNotFoundError,
    execute_ritual,
    get_adhd_tax_report,
    get_latest_briefing,
    list_briefings,
    list_emails,
    list_ritual_schedules,
    list_workflow_runs,
    mark_finding_kept,
    queue_next_cancellation_draft,
    retry_workflow_run,
    sync_emails,
    update_ritual_schedule,
)


def create_rituals_router(db: Database, settings: Settings) -> APIRouter:
    """Create the combined /rituals and /emails API router."""
    router = APIRouter(tags=["rituals"])

    @router.get("/rituals/schedules", response_model=list[RitualScheduleOut])
    def get_schedules() -> list[RitualScheduleOut]:
        return list_ritual_schedules(db)

    @router.patch("/rituals/schedules/{workflow_name}", response_model=RitualScheduleOut)
    def patch_schedule(
        workflow_name: str,
        payload: RitualScheduleUpdate,
    ) -> RitualScheduleOut:
        try:
            return update_ritual_schedule(db, workflow_name, payload)
        except UnknownRitualError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    @router.post("/rituals/run/{workflow_name}", response_model=WorkflowRunOut)
    def post_run_ritual(
        workflow_name: str,
        params: Annotated[dict[str, Any] | None, Body()] = None,
    ) -> WorkflowRunOut:
        try:
            return execute_ritual(
                db,
                settings,
                workflow_name,
                trigger_source="manual",
                params=params,
            )
        except UnknownRitualError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.get("/rituals/runs", response_model=list[WorkflowRunOut])
    def get_runs(
        limit: int = Query(default=20, ge=1, le=200),
        status_filter: str | None = Query(default=None, alias="status"),
    ) -> list[WorkflowRunOut]:
        return list_workflow_runs(db, limit=limit, status=status_filter)

    @router.post("/rituals/runs/{run_id}/retry", response_model=WorkflowRunOut)
    def post_retry_run(run_id: str) -> WorkflowRunOut:
        try:
            return retry_workflow_run(db, settings, run_id)
        except WorkflowRunNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.get("/rituals/briefings/latest", response_model=BriefingOut | None)
    def get_latest(
        kind: Literal["morning_briefing", "evening_done_list"] = Query(default="morning_briefing"),
    ) -> BriefingOut | None:
        return get_latest_briefing(db, kind=kind)

    @router.get("/rituals/briefings", response_model=list[BriefingOut])
    def get_briefings(
        limit: int = Query(default=10, ge=1, le=100),
    ) -> list[BriefingOut]:
        return list_briefings(db, limit=limit)

    @router.get("/rituals/adhd-tax", response_model=AdhdTaxReportOut)
    def get_tax_report() -> AdhdTaxReportOut:
        return get_adhd_tax_report(db)

    @router.post("/rituals/adhd-tax/queue-next", response_model=ApprovalOut | None)
    def post_queue_next() -> ApprovalOut | None:
        return queue_next_cancellation_draft(db)

    @router.post(
        "/rituals/adhd-tax/{finding_id}/keep",
        response_model=SubscriptionFindingOut,
    )
    def post_keep_finding(finding_id: str) -> SubscriptionFindingOut:
        try:
            return mark_finding_kept(db, finding_id)
        except SubscriptionFindingNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.post("/rituals/test-notify", response_model=NotifyResultOut)
    def post_test_notify() -> NotifyResultOut:
        return NotificationService(settings).send(
            "Focus OS test nudge",
            "Your calm ritual push notifications are wired up.",
            priority="default",
        )

    @router.get("/emails", response_model=list[EmailMessageOut])
    def get_emails(
        folder: Annotated[EmailFolder | None, Query()] = None,
        limit: int = Query(default=20, ge=1, le=200),
    ) -> list[EmailMessageOut]:
        return list_emails(db, folder=folder, limit=limit)

    @router.post("/emails/sync")
    def post_sync_emails(payload: EmailSyncRequest) -> dict[str, Any]:
        messages = sync_emails(db, payload)
        return {"synced": len(messages), "messages": [m.model_dump() for m in messages]}

    return router
