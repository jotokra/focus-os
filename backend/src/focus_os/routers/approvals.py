"""FastAPI router for the A4 human-in-the-loop approval queue."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import ApprovalCreate, ApprovalDecisionIn, ApprovalOut
from focus_os.services.approvals import (
    ApprovalAlreadyDecidedError,
    ApprovalNotFoundError,
    create_approval,
    decide_approval,
    list_approvals,
)


def create_approvals_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /approvals router enforcing A4 audit semantics."""
    _ = settings
    router = APIRouter(prefix="/approvals", tags=["approvals"])

    @router.get("", response_model=list[ApprovalOut])
    def get_approvals(
        status_filter: str | None = Query(default=None, alias="status"),
        kind: str | None = Query(default=None),
    ) -> list[ApprovalOut]:
        return list_approvals(db, status=status_filter, kind=kind)

    @router.post("", response_model=ApprovalOut, status_code=status.HTTP_201_CREATED)
    def post_approval(payload: ApprovalCreate) -> ApprovalOut:
        return create_approval(db, payload)

    @router.post("/{approval_id}/decide", response_model=ApprovalOut)
    def post_decide(approval_id: str, payload: ApprovalDecisionIn) -> ApprovalOut:
        try:
            return decide_approval(db, approval_id, payload)
        except ApprovalNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ApprovalAlreadyDecidedError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return router
