"""REST API router for Obsidian Vault indexing, hybrid search, and jailed note I/O."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    VaultAppendRequest,
    VaultIndexStats,
    VaultNoteOut,
    VaultSearchMode,
    VaultSearchResponse,
)
from focus_os.services.vault import VaultService


def create_vault_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /vault router backed by VaultService."""
    router = APIRouter(tags=["vault"])
    service = VaultService(db, settings)

    @router.post("/vault/reindex", response_model=VaultIndexStats)
    def reindex_vault() -> VaultIndexStats:
        return service.reindex()

    @router.get("/vault/search", response_model=VaultSearchResponse)
    def search_vault(
        q: str = Query(..., min_length=0, description="Search query text"),
        mode: Annotated[VaultSearchMode, Query()] = "hybrid",
        limit: int = Query(default=10, ge=1, le=100),
    ) -> VaultSearchResponse:
        return service.search(query=q, mode=mode, limit=limit)

    @router.get("/vault/note", response_model=VaultNoteOut)
    def read_vault_note(path: str = Query(..., min_length=1)) -> VaultNoteOut:
        try:
            return service.read_note(path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/vault/append", response_model=VaultNoteOut)
    def append_vault_note(body: VaultAppendRequest) -> VaultNoteOut:
        try:
            return service.append_note(
                rel_path=body.rel_path,
                markdown=body.markdown,
                heading=body.heading,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
