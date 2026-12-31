"""FastAPI router for Phase 4 eBay / Resale Photo Drop-Zone endpoints."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    ResaleCondition,
    ResaleFormat,
    ResaleListingOut,
    ResaleListingUpdate,
    ResalePublishRequest,
    ResaleRejectRequest,
    ResaleSyncResultOut,
)
from focus_os.services.ebay import (
    InvalidProductImageError,
    ResaleListingNotFoundError,
    ResaleStateError,
    approve_and_publish_listing,
    delete_resale_listing,
    get_resale_listing,
    ingest_resale_photos,
    list_resale_listings,
    reject_resale_listing,
    resolve_resale_photo_path,
    sync_ebay_dropzone,
    update_resale_listing,
)


def create_ebay_router(db: Database, settings: Settings) -> APIRouter:
    """Create the /ebay REST API router."""
    router = APIRouter(tags=["ebay"])

    @router.get("/ebay/listings", response_model=list[ResaleListingOut])
    def get_listings(
        status_filter: str | None = Query(default=None, alias="status"),
        limit: int = Query(default=30, ge=1, le=200),
    ) -> list[ResaleListingOut]:
        return list_resale_listings(db, status=status_filter, limit=limit)

    @router.get("/ebay/listings/{listing_id}", response_model=ResaleListingOut)
    def get_listing_by_id(listing_id: str) -> ResaleListingOut:
        listing = get_resale_listing(db, listing_id)
        if listing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Resale listing '{listing_id}' not found",
            )
        return listing

    @router.post(
        "/ebay/ingest",
        response_model=ResaleListingOut,
        status_code=status.HTTP_201_CREATED,
    )
    async def post_ingest_listing(
        files: Annotated[list[UploadFile], File(...)],
        item_hint: Annotated[str, Form()] = "",
        condition: Annotated[ResaleCondition, Form()] = "USED_GOOD",
        listing_format: Annotated[ResaleFormat, Form()] = "AUCTION",
        suggested_price: Annotated[float | None, Form()] = None,
        marketplace: Annotated[str | None, Form()] = None,
    ) -> ResaleListingOut:
        if not files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one product photo is required.",
            )
        photos_bytes: list[bytes] = []
        filenames: list[str] = []
        for upload in files:
            raw = await upload.read()
            if not raw:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Uploaded file '{upload.filename or 'unknown'}' is empty.",
                )
            photos_bytes.append(raw)
            filenames.append(upload.filename or "")
        try:
            return ingest_resale_photos(
                db,
                settings,
                photos_bytes,
                filenames=filenames,
                item_hint=item_hint,
                condition=condition,
                listing_format=listing_format,
                suggested_price=suggested_price,
                marketplace=marketplace,
                source="upload",
            )
        except InvalidProductImageError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

    @router.patch("/ebay/listings/{listing_id}", response_model=ResaleListingOut)
    def patch_listing(listing_id: str, patch: ResaleListingUpdate) -> ResaleListingOut:
        try:
            return update_resale_listing(db, listing_id, patch)
        except ResaleListingNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except ResaleStateError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

    @router.post("/ebay/listings/{listing_id}/approve-publish", response_model=ResaleListingOut)
    def post_approve_publish(listing_id: str, req: ResalePublishRequest) -> ResaleListingOut:
        try:
            return approve_and_publish_listing(db, settings, listing_id, req)
        except ResaleListingNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except ResaleStateError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

    @router.post("/ebay/listings/{listing_id}/reject", response_model=ResaleListingOut)
    def post_reject_listing(listing_id: str, req: ResaleRejectRequest) -> ResaleListingOut:
        try:
            return reject_resale_listing(db, listing_id, notes=req.notes)
        except ResaleListingNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except ResaleStateError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

    @router.get("/ebay/listings/{listing_id}/photos/{kind}/{index}")
    def get_listing_photo(
        listing_id: str,
        kind: Literal["before", "after"],
        index: int,
    ) -> FileResponse:
        resolved = resolve_resale_photo_path(settings, listing_id, kind, index)
        if resolved is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resale photo not found",
            )
        return FileResponse(resolved, media_type="image/jpeg", filename=resolved.name)

    @router.post("/ebay/sync-inbox", response_model=ResaleSyncResultOut)
    def post_sync_inbox() -> ResaleSyncResultOut:
        return sync_ebay_dropzone(db, settings)

    @router.delete("/ebay/listings/{listing_id}")
    def delete_listing_by_id(listing_id: str) -> dict[str, object]:
        deleted = delete_resale_listing(db, settings, listing_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Resale listing '{listing_id}' not found",
            )
        return {"deleted": True, "id": listing_id}

    return router
