# `rituals.py` — Agentic Rituals, Email Cache & ADHD Tax Audit

## Purpose
Implements Focus OS Phase 2 autonomous rituals backed by SQLite, the Obsidian Vault (`Daily/YYYY-MM-DD.md`), `A4` approvals, and optional push notifications:
- `morning_briefing`: Top 3, 2-min Quick Win, calendar, top 3 unread/recent emails, open promises.
- `evening_done_list`: Guilt-free Did-Do recap of completed tasks, focus sessions, calendar, and sent emails (**zero open to-dos**).
- `adhd_tax_audit`: Scans inbox receipts for recurring subscriptions/free trials, totals verified monthly bleed, flags uncertain items, and queues **at most one** `A4` cancellation draft at a time.

## Invariants
- `ensure_default_schedules` uses `INSERT OR IGNORE` so user cron edits survive restarts.
- `kept` / `cancelled` subscription findings are never re-flagged on subsequent audits.
- Non-fatal integration failures (IMAP, Vault, push) yield `status="degraded"` with an actionable `recovery_hint` instead of crashing the ritual.
- `retry_workflow_run` re-runs the prior workflow with `trigger_source="retry"` and `attempt_count + 1`.
