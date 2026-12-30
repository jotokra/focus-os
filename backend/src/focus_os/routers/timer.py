"""FastAPI router for Pomodoro/Body Double focus sessions and SSE streaming."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    FocusSessionCheckinIn,
    FocusSessionCompleteIn,
    FocusSessionOut,
    FocusSessionStart,
)
from focus_os.services.tasks import TaskNotFoundError
from focus_os.services.timer import (
    SessionNotFoundError,
    checkin_session,
    complete_session,
    get_active_session,
    start_session,
)


def create_timer_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /timer router including SSE /timer/stream."""
    _ = settings
    router = APIRouter(prefix="/timer", tags=["timer"])

    @router.post("/start", response_model=FocusSessionOut, status_code=status.HTTP_201_CREATED)
    def post_start(payload: FocusSessionStart) -> FocusSessionOut:
        try:
            return start_session(db, payload)
        except TaskNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.get("/active", response_model=FocusSessionOut | None)
    def get_active() -> FocusSessionOut | None:
        return get_active_session(db)

    @router.post("/{session_id}/checkin", response_model=FocusSessionOut)
    def post_checkin(session_id: str, payload: FocusSessionCheckinIn) -> FocusSessionOut:
        try:
            return checkin_session(db, session_id, payload)
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.post("/{session_id}/complete", response_model=FocusSessionOut)
    def post_complete(session_id: str, payload: FocusSessionCompleteIn) -> FocusSessionOut:
        try:
            return complete_session(db, session_id, payload)
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.get("/stream")
    async def stream_timer(
        request: Request,
        max_events: int | None = Query(default=None, ge=1, le=3600),
    ) -> StreamingResponse:
        """Emit SSE snapshots of the active focus session."""

        async def event_generator() -> AsyncIterator[str]:
            sent = 0
            while True:
                if await request.is_disconnected():
                    break
                active = get_active_session(db)
                data = json.dumps(active.model_dump() if active is not None else None)
                yield f"event: timer\ndata: {data}\n\n"
                sent += 1
                if max_events is not None and sent >= max_events:
                    break
                await asyncio.sleep(1.0)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return router
