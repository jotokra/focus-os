"""FastMCP tools and resources for Phase 4 eBay / Resale Photo Drop-Zone."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from fastmcp import FastMCP

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import ResaleCondition, ResaleFormat, ResalePublishRequest
from focus_os.services.ebay import (
    approve_and_publish_listing,
    ingest_resale_photos,
)
from focus_os.services.ebay import (
    list_resale_listings as svc_list_resale_listings,
)
from focus_os.services.ebay import (
    sync_ebay_dropzone as svc_sync_ebay_dropzone,
)


def register_ebay_tools(mcp: FastMCP, db: Database, settings: Settings) -> None:
    """Register Phase 4 eBay / Resale Photo Drop-Zone MCP tools and resource."""

    @mcp.tool()
    def list_resale_listings(
        status: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """List resale listings ordered newest first with optional status filter."""
        return [
            item.model_dump() for item in svc_list_resale_listings(db, status=status, limit=limit)
        ]

    @mcp.tool()
    def draft_resale_from_files(
        file_paths: list[str],
        item_hint: str = "",
        condition: ResaleCondition = "USED_GOOD",
        listing_format: ResaleFormat = "AUCTION",
    ) -> dict[str, Any]:
        """Deterministically polish local product photos and draft a pending A4 eBay listing."""
        if not file_paths:
            raise ValueError("file_paths must contain at least one image path.")
        photos_bytes: list[bytes] = []
        filenames: list[str] = []
        for raw_path in file_paths:
            path = Path(raw_path).expanduser()
            if not path.is_file():
                raise ValueError(f"Image file not found: {raw_path}")
            photos_bytes.append(path.read_bytes())
            filenames.append(path.name)
        return ingest_resale_photos(
            db,
            settings,
            photos_bytes,
            filenames=filenames,
            item_hint=item_hint,
            condition=condition,
            listing_format=listing_format,
            source="mcp",
        ).model_dump()

    @mcp.tool()
    def sync_ebay_dropzone() -> dict[str, Any]:
        """Scan the configured eBay inbox folder and optional Photos album for new item photos."""
        return svc_sync_ebay_dropzone(db, settings).model_dump()

    @mcp.tool()
    def publish_resale_listing(
        listing_id: str,
        confirm_a4_approval: bool = False,
        mode: Literal["publish", "draft_only"] = "draft_only",
        notes: str = "",
    ) -> dict[str, Any]:
        """Save an eBay draft locally or publish live ONLY after explicit A4 confirmation."""
        if not confirm_a4_approval:
            raise ValueError(
                "Refused: A4 human approval is required before saving/publishing an eBay listing. "
                "Ask the user to review the listing and retry with confirm_a4_approval=True."
            )
        return approve_and_publish_listing(
            db,
            settings,
            listing_id,
            ResalePublishRequest(mode=mode, notes=notes),
        ).model_dump()

    @mcp.resource("focus://ebay/recent")
    def resource_recent_ebay() -> str:
        """JSON snapshot of the 10 most recent resale listings."""
        listings = [item.model_dump() for item in svc_list_resale_listings(db, limit=10)]
        return json.dumps(listings)
