# `calendar.py` — Calendar Cache, ICS Parser & Workflow Triggers

## Purpose
Maintains the local `calendar_cache` table (via direct event sync or RFC 5545 `.ics` feeds) and dispatches workflow runs recorded in `workflow_runs`.

## Key Design Decisions
- **Deterministic upsert IDs:** Uses caller-provided `id` (or `ics-<UID>` for ICS imports) and falls back to a SHA-256 hash of `source|title|start_at` so repeated syncs are idempotent.
- **RFC 5545 ICS parser:** Unfolds folded continuation lines, unescapes `\\n`, `\\,`, `\\;`, `\\\\`, handles `VALUE=DATE` all-day events, UTC `Z` timestamps, `TZID` conversion via `zoneinfo`, and `DURATION` fallback when `DTEND` is omitted.
- **Workflow execution:** Handles `reindex_vault` and `sync_calendar_ics` locally inside Focus OS; forwards unknown workflow names to `{n8n_base_url}/webhook/{workflow_name}` with optional `X-Focus-Webhook-Secret`, recording clean `failed` status on network/HTTP errors instead of raising 500s.
