"""REST API router for calendar cache sync, ICS import, and workflow triggers."""

from __future__ import annotations

from typing import Annotated

import httpx
from fastapi import APIRouter, Body, HTTPException, Query
from pydantic import BaseModel

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    CalendarEventOut,
    CalendarSyncRequest,
    WorkflowRunOut,
    WorkflowTriggerRequest,
)
from focus_os.services.calendar import CalendarService


class CalendarSyncResponse(BaseModel):
    synced: int
    events: list[CalendarEventOut]


class CalendarIcsSyncRequest(BaseModel):
    ics_text: str | None = None
    url: str | None = None


def create_calendar_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /calendar and /workflows routers backed by CalendarService."""
    router = APIRouter(tags=["calendar"])
    service = CalendarService(db, settings)

    @router.get("/calendar/events", response_model=list[CalendarEventOut])
    def list_calendar_events(
        date: str | None = Query(default=None, description="ISO date YYYY-MM-DD"),
        days: int = Query(default=2, ge=1, le=60),
    ) -> list[CalendarEventOut]:
        try:
            return service.list_events(target_date=date, days=days)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid date parameter: {exc}") from exc

    @router.post("/calendar/sync", response_model=CalendarSyncResponse)
    def sync_calendar_events(body: CalendarSyncRequest) -> CalendarSyncResponse:
        count, events = service.sync_events(body)
        return CalendarSyncResponse(synced=count, events=events)

    @router.post("/calendar/sync-ics", response_model=CalendarSyncResponse)
    def sync_calendar_ics(
        body: Annotated[CalendarIcsSyncRequest | None, Body()] = None,
    ) -> CalendarSyncResponse:
        try:
            count, events = service.sync_ics(
                ics_text=body.ics_text if body else None,
                url=body.url if body else None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"ICS fetch failed: {exc}") from exc
        return CalendarSyncResponse(synced=count, events=events)

    @router.post("/workflows/trigger", response_model=WorkflowRunOut)
    def trigger_workflow(body: WorkflowTriggerRequest) -> WorkflowRunOut:
        return service.trigger_workflow(body, trigger_source="api")

    return router
