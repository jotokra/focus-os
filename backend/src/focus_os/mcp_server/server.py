"""Unified FastMCP server for Focus OS (Streamable HTTP + local stdio)."""

from __future__ import annotations

from collections.abc import Callable

from fastmcp import FastMCP

from focus_os.config import Settings, get_settings
from focus_os.db import Database

ToolRegistrar = Callable[[FastMCP, Database, Settings], None]


def _optional_register(
    mcp: FastMCP,
    db: Database,
    settings: Settings,
    module_name: str,
    func_name: str,
) -> None:
    """Import and invoke a tool registrar if present (supports phased parallel tracks)."""
    import importlib

    try:
        mod = importlib.import_module(module_name)
    except ModuleNotFoundError:
        return
    registrar: ToolRegistrar | None = getattr(mod, func_name, None)
    if registrar is not None:
        registrar(mcp, db, settings)


def create_mcp_server(db: Database, settings: Settings) -> FastMCP:
    """Build the unified Focus OS FastMCP instance with all registered tools & resources."""
    mcp = FastMCP(
        name="focus-os",
        instructions=(
            "Focus OS — a sovereign, ADHD-friendly cockpit and Obsidian Vault Second Brain. "
            "Follow ADHD principles: keep responses concise, highlight Top 3 and one "
            "2-minute Quick Win, give buffered time estimates, keep Done Lists free of "
            "to-dos, and never execute external actions without explicit A4 approval."
        ),
    )

    @mcp.tool()
    def focus_health() -> dict[str, object]:
        """Check Focus OS database and Vault readiness."""
        with db.connect() as conn:
            indexed = int(conn.execute("SELECT COUNT(*) FROM vault_index").fetchone()[0])
        return {
            "status": "ok",
            "vault_exists": settings.vault_path.exists(),
            "vault_indexed_count": indexed,
        }

    _optional_register(mcp, db, settings, "focus_os.mcp_server.tools_core", "register_core_tools")
    _optional_register(mcp, db, settings, "focus_os.mcp_server.tools_brain", "register_brain_tools")
    _optional_register(
        mcp, db, settings, "focus_os.mcp_server.tools_rituals", "register_ritual_tools"
    )
    _optional_register(
        mcp, db, settings, "focus_os.mcp_server.tools_documents", "register_document_tools"
    )
    _optional_register(
        mcp, db, settings, "focus_os.mcp_server.tools_ebay", "register_ebay_tools"
    )
    return mcp


def main_stdio() -> None:
    """Entrypoint for running Focus OS MCP over local stdio transport."""
    settings = get_settings()
    db = Database(settings.db_path)
    db.init_schema()
    mcp = create_mcp_server(db, settings)
    mcp.run(transport="stdio")
