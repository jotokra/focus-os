"""FastMCP tools and resources for ~/Vault Second Brain, brain dumps, calendar, and workflows."""

from __future__ import annotations

import json
from typing import Any

from fastmcp import FastMCP

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    BrainDumpCreate,
    CalendarEventIn,
    CalendarSyncRequest,
    VaultSearchMode,
    WorkflowTriggerRequest,
)
from focus_os.services.brain_dump import BrainDumpService
from focus_os.services.calendar import CalendarService
from focus_os.services.vault import VaultService


def register_brain_tools(mcp: FastMCP, db: Database, settings: Settings) -> None:
    """Register Track B Second Brain, brain-dump, calendar, and workflow MCP tools/resources."""
    vault = VaultService(db, settings)
    brain_dump = BrainDumpService(db, settings)
    calendar = CalendarService(db, settings)

    @mcp.tool()
    def vault_search(
        query: str,
        mode: VaultSearchMode = "hybrid",
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search the Obsidian Vault using hybrid (RRF), FTS5 BM25, or local semantic search."""
        return vault.search(query=query, mode=mode, limit=limit).model_dump()

    @mcp.tool()
    def vault_read_note(path: str) -> dict[str, Any]:
        """Read a markdown note strictly inside ~/Vault by relative path."""
        return vault.read_note(path).model_dump()

    @mcp.tool()
    def vault_append_note(
        path: str,
        markdown: str,
        heading: str | None = None,
    ) -> dict[str, Any]:
        """Atomically append markdown to a Vault note (optionally under ## heading) and re-index."""
        return vault.append_note(rel_path=path, markdown=markdown, heading=heading).model_dump()

    @mcp.tool()
    def vault_reindex() -> dict[str, Any]:
        """Run a non-destructive incremental reindex of ~/Vault markdown notes."""
        return vault.reindex().model_dump()

    @mcp.tool()
    def capture_brain_dump(
        text: str,
        source: str = "mcp",
        auto_create_tasks: bool = True,
        save_to_vault: bool = True,
    ) -> dict[str, Any]:
        """Capture and triage a raw brain dump into tasks and an Inbox Vault note."""
        req = BrainDumpCreate(
            raw_text=text,
            source=source,
            auto_create_tasks=auto_create_tasks,
            save_to_vault=save_to_vault,
        )
        return brain_dump.create_dump(req).model_dump()

    @mcp.tool()
    def sync_calendar_events(
        events: list[dict[str, Any]],
        replace_source: str | None = None,
    ) -> dict[str, Any]:
        """Upsert calendar events into the local Focus OS calendar cache."""
        parsed = [CalendarEventIn.model_validate(item) for item in events]
        count, synced = calendar.sync_events(
            CalendarSyncRequest(events=parsed, replace_source=replace_source)
        )
        return {"synced": count, "events": [ev.model_dump() for ev in synced]}

    @mcp.tool()
    def trigger_workflow(
        workflow_name: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run a built-in Focus OS workflow (reindex_vault, sync_calendar_ics) or n8n webhook."""
        req = WorkflowTriggerRequest(workflow_name=workflow_name, params=params or {})
        return calendar.trigger_workflow(req, trigger_source="mcp").model_dump()

    @mcp.resource("focus://vault/recent")
    def recent_vault_notes() -> str:
        """Return JSON list of the 10 most recently indexed Vault notes."""
        return json.dumps(vault.recent_notes(limit=10), ensure_ascii=False)
