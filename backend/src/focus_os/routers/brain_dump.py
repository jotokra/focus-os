"""REST API router for brain-dump capture and ADHD triage."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import BrainDumpCreate, BrainDumpOut
from focus_os.services.brain_dump import BrainDumpService


def create_brain_dump_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /brain-dumps router backed by BrainDumpService."""
    router = APIRouter(tags=["brain-dumps"])
    service = BrainDumpService(db, settings)

    @router.post("/brain-dumps", response_model=BrainDumpOut, status_code=201)
    def create_brain_dump(body: BrainDumpCreate) -> BrainDumpOut:
        try:
            return service.create_dump(body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/brain-dumps", response_model=list[BrainDumpOut])
    def list_brain_dumps(limit: int = Query(default=20, ge=1, le=100)) -> list[BrainDumpOut]:
        return service.list_dumps(limit=limit)

    return router
