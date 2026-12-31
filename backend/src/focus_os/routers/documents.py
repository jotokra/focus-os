"""FastAPI router for Phase 3 Documents Photo Drop-Zone endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import DocumentOut, DocumentSyncResultOut
from focus_os.services.documents import (
    InvalidDocumentImageError,
    delete_document,
    get_document,
    get_document_row,
    ingest_document_pages,
    list_documents,
    resolve_document_file,
    sync_document_dropzone,
)


def create_documents_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /documents REST API router."""
    router = APIRouter(tags=["documents"])

    @router.get("/documents", response_model=list[DocumentOut])
    def get_documents(
        category: str | None = Query(default=None),
        limit: int = Query(default=30, ge=1, le=200),
    ) -> list[DocumentOut]:
        return list_documents(db, category=category, limit=limit)

    @router.get("/documents/{doc_id}", response_model=DocumentOut)
    def get_document_by_id(doc_id: str) -> DocumentOut:
        doc = get_document(db, doc_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{doc_id}' not found",
            )
        return doc

    @router.get("/documents/{doc_id}/pdf")
    def get_document_pdf(doc_id: str) -> FileResponse:
        row = get_document_row(db, doc_id)
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{doc_id}' not found",
            )
        resolved = resolve_document_file(str(row["pdf_path"]), settings)
        if resolved is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document PDF file not found",
            )
        return FileResponse(resolved, media_type="application/pdf", filename=resolved.name)

    @router.get("/documents/{doc_id}/preview")
    def get_document_preview(doc_id: str) -> FileResponse:
        row = get_document_row(db, doc_id)
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{doc_id}' not found",
            )
        raw_preview = str(row["preview_path"]) if row["preview_path"] is not None else None
        resolved = resolve_document_file(raw_preview, settings)
        if resolved is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document preview image not found",
            )
        return FileResponse(resolved, media_type="image/png", filename=resolved.name)

    @router.post(
        "/documents/ingest",
        response_model=DocumentOut,
        status_code=status.HTTP_201_CREATED,
    )
    async def post_ingest_document(
        files: Annotated[list[UploadFile], File(...)],
        title_hint: Annotated[str, Form()] = "",
        category_override: Annotated[str | None, Form()] = None,
        bw_mode: Annotated[bool, Form()] = True,
    ) -> DocumentOut:
        if not files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one image file is required.",
            )
        pages_bytes: list[bytes] = []
        for upload in files:
            raw = await upload.read()
            if not raw:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Uploaded file '{upload.filename or 'unknown'}' is empty.",
                )
            pages_bytes.append(raw)
        try:
            return ingest_document_pages(
                db,
                settings,
                pages_bytes,
                title_hint=title_hint,
                category_override=category_override,
                bw_mode=bw_mode,
                source="upload",
            )
        except InvalidDocumentImageError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

    @router.post("/documents/sync-inbox", response_model=DocumentSyncResultOut)
    def post_sync_inbox() -> DocumentSyncResultOut:
        return sync_document_dropzone(db, settings)

    @router.delete("/documents/{doc_id}")
    def delete_document_by_id(doc_id: str) -> dict[str, object]:
        deleted = delete_document(db, settings, doc_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{doc_id}' not found",
            )
        return {"deleted": True, "id": doc_id}

    return router
