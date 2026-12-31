# Focus OS — Agent Contract (`AGENTS.md`)

Binding agentic engineering contract for the **Focus OS** repository.

## What this is

**Focus OS** is a local-first, self-hosted, **MCP-first personal ADHD cockpit and Obsidian Vault Second Brain**. Run the server on a home server or laptop and access it from all your devices (desktop, laptop, tablet, Android, iPhone) via a responsive **Flutter** client (Web PWA first, native builds ready) and connect AI coding/assistant agents directly over MCP.

- **Dual-surface core:** Every capability lives in `backend/src/focus_os/services/` and is exposed via both **FastAPI REST/SSE (`/api/v1/*`)** and **FastMCP (`/mcp` Streamable HTTP + `stdio`)**.
- **Shared Second Brain:** Non-destructively indexes an Obsidian-compatible Markdown vault (`~/Vault` by default, configurable via `FOCUS_VAULT_PATH`) in SQLite (`FTS5` + local semantic embeddings) while keeping operational state (tasks, Top 3, 2-min Quick Win, timers, brain dumps, calendar cache, `A4` approvals, intake dedupe) in `data/focus_os.db`.
- **Mandatory `A4` Gate:** No irreversible external action (publishing listings, sending emails, deleting originals) executes without explicit approval via `approval_items`.

## Where it runs

- **Bind:** `127.0.0.1:7892` by default (configurable via `FOCUS_HOST` / `FOCUS_PORT`, optionally fronted by Caddy/Nginx on your LAN or private VPN — see `ops/caddy/Caddyfile.example`).
- **Data:** SQLite WAL DB at `data/focus_os.db` (gitignored); Markdown Vault at `FOCUS_VAULT_PATH` (never mutated by tests — tests always use temp fixtures).

## Stack

- **Backend & MCP:** Python 3.12+ via `uv`, `FastAPI`, `FastMCP`, `Pydantic v2`, `SQLite` (WAL + FTS5), `uvicorn`, `httpx`, `pyyaml`.
- **Frontend:** Dart + Flutter (`go_router`, `http`, feature-first MVVM architecture: `data/` + `ui/core/` + `ui/features/`).
- **Scheduler (Phase 2):** Built-in in-process `RitualScheduler` (`services/scheduler.py`) with 5-field cron, missed-run catch-up, idempotent slot keys, and MCP error recovery — plus optional `n8n` webhook triggers (`ops/n8n/`).

## Engineering Conventions

- **Single verification gate:** Run `make check` before every commit (`bash scripts/sanitize.sh`, `uv run ruff check src tests`, `uv run pyright`, `uv run pytest`, `flutter analyze`, `flutter test`).
- **Contract parity:** `tests/test_contracts.py` exports `docs/contracts/openapi.json` and `docs/contracts/mcp-tools.json` and enforces REST/MCP parity.
- **Per-file docs:** Every non-trivial module (`config.py`, `db.py`, `models.py`, `app.py`, services, MCP server) carries a concise `<name>.md` sibling doc.
- **Zero-touch Vault in tests:** Tests MUST override `FOCUS_VAULT_PATH` and `FOCUS_DB_PATH` to `tmp_path`. Never run tests against a real user vault.
- **ADHD UX invariants:** Max 3 Top-3 tasks; always surface 1 easiest 2-min Quick Win; honest buffered time estimates (`est_minutes` + `buffer_minutes`); Done List returns **only** completed/finished items (zero to-dos).
- **Secrets:** Never commit secrets, personal paths, or private LAN IPs. Supply optional tokens via local gitignored `.env` or your OS secret manager.

## Deploy + test

```bash
make check          # Sanitize tripwire + backend + frontend + contract checks
make build-web      # Build Flutter Web into frontend/build/web (served by FastAPI)
make dev            # Local uvicorn on 127.0.0.1:7892
make mcp-stdio      # Run FastMCP server over stdio for local agent clients
```

## File map

- `.docs/frozen/SUPERPROMPT.md` — Master system & agent context prompt
- `.docs/frozen/ARCHITECTURE.md` — Architecture & phased build plan
- `.kanban/` — Source-of-truth roadmap (`README.md`, `roadmap.md`, `cards/*.md`)
- `backend/src/focus_os/` — Domain core, REST API, FastMCP server, SQLite & Vault engine
- `frontend/` — Flutter Web & multi-platform ADHD cockpit
- `docs/` — GitHub Pages product page (`docs/index.html`) and exported API/MCP contracts (`docs/contracts/`)
- `ops/` — Example Caddy, launchd, and `n8n` workflow templates
- `scripts/sanitize.sh` — Personal-info & secret tripwire
