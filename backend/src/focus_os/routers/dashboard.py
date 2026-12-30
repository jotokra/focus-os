"""FastAPI router for Today cockpit and zero-todo Done List snapshots."""

from __future__ import annotations

from fastapi import APIRouter, Query

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import DoneListResponse, TodayDashboardResponse
from focus_os.services.tasks import build_done_list, build_today_dashboard


def create_dashboard_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /dashboard router backed directly by SQLite."""
    _ = settings
    router = APIRouter(prefix="/dashboard", tags=["dashboard"])

    @router.get("/today", response_model=TodayDashboardResponse)
    def get_today(
        date: str | None = Query(default=None),
    ) -> TodayDashboardResponse:
        return build_today_dashboard(db, date)

    @router.get("/done", response_model=DoneListResponse)
    def get_done(
        date: str | None = Query(default=None),
    ) -> DoneListResponse:
        return build_done_list(db, date)

    return router
