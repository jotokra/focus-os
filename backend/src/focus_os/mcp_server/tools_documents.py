"""FastMCP tools and resources for Phase 3 Documents Photo Drop-Zone."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.services.documents import get_document as svc_get_document
from focus_os.services.documents import ingest_document_pages
from focus_os.services.documents import list_documents as svc_list_documents
from focus_os.services.documents import sync_document_dropzone as svc_sync_document_dropzone


def register_document_tools(mcp: FastMCP, db: Database, settings: Settings) -> None:
    """Register Phase 3 Documents Photo Drop-Zone MCP tools and resource."""

    @mcp.tool()
    def list_documents(
        category: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """List processed documents ordered newest first with optional category filter."""
        return [
            item.model_dump() for item in svc_list_documents(db, category=category, limit=limit)
        ]

    @mcp.tool()
    def get_document(document_id: str) -> dict[str, Any]:
        """Retrieve metadata, summary, deadline, and filing paths for one document."""
        doc = svc_get_document(db, document_id)
        if doc is None:
            raise ValueError(f"Document '{document_id}' not found")
        return doc.model_dump()

    @mcp.tool()
    def ingest_document_files(
        file_paths: list[str],
        title_hint: str = "",
        category_override: str | None = None,
        bw_mode: bool = True,
    ) -> dict[str, Any]:
        """Enhance, OCR, triage, and file one or more local image files into a single PDF."""
        if not file_paths:
            raise ValueError("file_paths must contain at least one image path.")
        pages_bytes: list[bytes] = []
        for raw_path in file_paths:
            path = Path(raw_path).expanduser()
            if not path.is_file():
                raise ValueError(f"Image file not found: {raw_path}")
            pages_bytes.append(path.read_bytes())
        return ingest_document_pages(
            db,
            settings,
            pages_bytes,
            title_hint=title_hint,
            category_override=category_override,
            bw_mode=bw_mode,
            source="mcp",
        ).model_dump()

    @mcp.tool()
    def sync_document_dropzone() -> dict[str, Any]:
        """Scan the configured inbox folder and optional Photos album for new documents."""
        return svc_sync_document_dropzone(db, settings).model_dump()

    @mcp.resource("focus://documents/recent")
    def resource_recent_documents() -> str:
        """JSON snapshot of the 10 most recently processed documents."""
        docs = [item.model_dump() for item in svc_list_documents(db, limit=10)]
        return json.dumps(docs)
