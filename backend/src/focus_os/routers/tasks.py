"""FastAPI router for core task CRUD and completion endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import TaskCreate, TaskOut, TaskUpdate
from focus_os.services.tasks import (
    TaskNotFoundError,
    complete_task,
    create_task,
    delete_task,
    list_tasks,
    update_task,
)


def create_tasks_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /tasks router backed by SQLite."""
    _ = settings
    router = APIRouter(prefix="/tasks", tags=["tasks"])

    @router.get("", response_model=list[TaskOut])
    def get_tasks(
        status_filter: str | None = Query(default=None, alias="status"),
        include_archived: bool = Query(default=False),
    ) -> list[TaskOut]:
        return list_tasks(db, status=status_filter, include_archived=include_archived)

    @router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
    def post_task(payload: TaskCreate) -> TaskOut:
        return create_task(db, payload)

    @router.patch("/{task_id}", response_model=TaskOut)
    def patch_task(task_id: str, payload: TaskUpdate) -> TaskOut:
        try:
            return update_task(db, task_id, payload)
        except TaskNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.post("/{task_id}/complete", response_model=TaskOut)
    def post_complete_task(task_id: str) -> TaskOut:
        try:
            return complete_task(db, task_id)
        except TaskNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.delete("/{task_id}")
    def remove_task(task_id: str) -> dict[str, object]:
        deleted = delete_task(db, task_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task '{task_id}' not found",
            )
        return {"deleted": True, "id": task_id}

    return router
