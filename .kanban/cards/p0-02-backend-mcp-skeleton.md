---
id: p0-02
title: Backend FastAPI and FastMCP skeleton with unified SQLite schema
status: done
lane: done
parent: root
depends_on: [p0-01]
parallel_safe: false
---
Bootstrap `backend/` with `uv`, `FastAPI`, `FastMCP`, `Pydantic v2`, SQLite WAL+FTS5 schema for V1-V4, shared `models.py`, `/healthz`, `/mcp` mount, and passing `ruff` + `pyright` + `pytest`.
