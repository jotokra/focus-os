# `mcp_server/server.py` — Unified FastMCP Server Contract

## Purpose
Exposes all Focus OS domain services as typed MCP tools and read-only `focus://` resources over both:
- **Streamable HTTP** mounted at `/mcp` inside the FastAPI server (`http://127.0.0.1:7892/mcp` or behind your local reverse proxy) for remote agents.
- **Local `stdio`** via `uv run focus-os-mcp` for same-host clients.

## Parallel Track Extension Hooks
- `tools_core.py` (`register_core_tools`): Tasks, Top 3, Quick Win, Pomodoro/Body Double, Done List, `A4` Approvals, Today Dashboard.
- `tools_brain.py` (`register_brain_tools`): `~/Vault/` hybrid search, path-jailed read/append, Brain Dump triage, Calendar sync, workflow trigger.
