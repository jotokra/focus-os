# `scheduler.py` — Pure-Python Cron & Idempotent Ritual Scheduler

## Purpose
Evaluates standard 5-field cron expressions (`minute hour dom month dow`) with zero extra dependencies and runs enabled rows from `ritual_schedules` on a polling `asyncio.Task` inside the FastAPI lifespan.

## Invariants
- Supports `*`, `*/n`, single values, ranges `a-b`, comma lists, and Sunday as both `0` and `7`.
- **Missed-run catch-up:** `most_recent_due_slot` scans backwards up to `catchup_window_minutes` so waking from sleep still executes a missed morning/evening ritual.
- **Idempotency:** Each due slot is atomically claimed via `last_slot_key` (`YYYY-MM-DDTHH:MM` UTC) before executing; subsequent ticks in the same slot never double-fire.
- Automatically retries transient `failed` runs up to 2 times during a scheduled tick.
