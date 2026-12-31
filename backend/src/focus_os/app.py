"""FastAPI application factory mounting REST/SSE API, FastMCP (/mcp), and Flutter Web SPA."""

from __future__ import annotations

import importlib
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from focus_os import __version__
from focus_os.config import Settings, get_settings
from focus_os.db import Database
from focus_os.mcp_server.server import create_mcp_server
from focus_os.models import HealthResponse

RouterFactory = Callable[[Database, Settings], APIRouter]

_ROUTER_SPECS: tuple[tuple[str, str], ...] = (
    ("focus_os.routers.tasks", "create_tasks_router"),
    ("focus_os.routers.timer", "create_timer_router"),
    ("focus_os.routers.approvals", "create_approvals_router"),
    ("focus_os.routers.dashboard", "create_dashboard_router"),
    ("focus_os.routers.vault", "create_vault_router"),
    ("focus_os.routers.brain_dump", "create_brain_dump_router"),
    ("focus_os.routers.calendar", "create_calendar_router"),
    ("focus_os.routers.rituals", "create_rituals_router"),
    ("focus_os.routers.documents", "create_documents_router"),
    ("focus_os.routers.ebay", "create_ebay_router"),
)


def _mount_optional_routers(app: FastAPI, db: Database, settings: Settings) -> None:
    """Attach feature routers that exist in the codebase (enables phased track builds)."""
    for module_name, factory_name in _ROUTER_SPECS:
        try:
            mod = importlib.import_module(module_name)
        except ModuleNotFoundError:
            continue
        factory: RouterFactory | None = getattr(mod, factory_name, None)
        if factory is not None:
            app.include_router(factory(db, settings), prefix="/api/v1")


def _mount_static_spa(app: FastAPI, static_dir: Path) -> None:
    """Serve built Flutter Web assets and SPA fallback when frontend/build/web exists."""
    index_html = static_dir / "index.html"
    if not index_html.is_file():
        return

    assets_dir = static_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="flutter-assets")

    canvaskit_dir = static_dir / "canvaskit"
    if canvaskit_dir.is_dir():
        app.mount("/canvaskit", StaticFiles(directory=str(canvaskit_dir)), name="canvaskit")

    @app.get("/", include_in_schema=False)
    async def serve_root() -> FileResponse:
        return FileResponse(index_html)

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa_or_file(full_path: str) -> FileResponse:
        if full_path.startswith(("api/", "mcp", "healthz", "docs", "openapi.json", "redoc")):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (static_dir / full_path).resolve()
        static_root = static_dir.resolve()
        if (
            candidate.is_relative_to(static_root)
            and candidate.is_file()
        ):
            return FileResponse(candidate)
        return FileResponse(index_html)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the configured Focus OS FastAPI application."""
    cfg = settings or get_settings()
    db = Database(cfg.db_path)
    db.init_schema()
    mcp = create_mcp_server(db, cfg)
    mcp_http_app: Any = mcp.http_app(path="/")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        db.init_schema()
        scheduler: Any = None
        if cfg.scheduler_enabled:
            try:
                sched_mod = importlib.import_module("focus_os.services.scheduler")
                sched_cls = getattr(sched_mod, "RitualScheduler", None)
                if sched_cls is not None:
                    scheduler = sched_cls(db, cfg)
                    scheduler.start()
                    _app.state.scheduler = scheduler
            except ModuleNotFoundError:
                scheduler = None
        async with AsyncExitStack() as stack:
            mcp_lifespan = getattr(mcp_http_app, "lifespan", None)
            if mcp_lifespan is not None:
                await stack.enter_async_context(mcp_lifespan(mcp_http_app))
            try:
                yield
            finally:
                if scheduler is not None:
                    await scheduler.stop()

    app = FastAPI(
        title="Focus OS API",
        version=__version__,
        description="Sovereign, MCP-first ADHD cockpit and ~/Vault/ Second Brain API.",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.db = db
    app.state.mcp = mcp

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def normalize_mcp_path(request: Request, call_next: Callable[..., Any]) -> Any:
        if request.scope.get("path") == "/mcp":
            request.scope["path"] = "/mcp/"
        return await call_next(request)

    @app.get("/healthz", response_model=HealthResponse, tags=["system"])
    def healthz() -> HealthResponse:
        with db.connect() as conn:
            conn.execute("SELECT 1").fetchone()
            indexed = int(conn.execute("SELECT COUNT(*) FROM vault_index").fetchone()[0])
        return HealthResponse(
            status="ok",
            version=__version__,
            db_ok=True,
            vault_exists=cfg.vault_path.exists(),
            vault_indexed_count=indexed,
        )

    _mount_optional_routers(app, db, cfg)
    app.mount("/mcp", mcp_http_app)
    _mount_static_spa(app, cfg.static_dir)
    return app


app = create_app()


def main() -> None:
    """Run Focus OS HTTP + MCP server via uvicorn."""
    cfg = get_settings()
    uvicorn.run(
        "focus_os.app:app",
        host=cfg.host,
        port=cfg.port,
        reload=False,
    )
