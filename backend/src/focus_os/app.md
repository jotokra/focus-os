# `app.py` — FastAPI + FastMCP + Flutter Web Composition Root

## Purpose
Wires together the SQLite WAL database, REST/SSE API routers (`/api/v1/*`), FastMCP Streamable HTTP server (`/mcp`), health probe (`/healthz`), and static Flutter Web SPA (`frontend/build/web`) on a single origin (`127.0.0.1:7892`, optionally fronted by a local HTTPS reverse proxy).

## Key Invariants
- Single origin eliminates CORS friction for the Flutter Web PWA across desktop and mobile devices.
- Lifespan combines SQLite schema init with FastMCP's HTTP session manager lifespan via `AsyncExitStack`.
- Static SPA catch-all strictly checks `candidate.is_relative_to(static_root)` and refuses to hijack `/api/*`, `/mcp`, `/healthz`, or `/docs`.
