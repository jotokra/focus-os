# `tasks.py` — Task CRUD, ADHD Invariants & Today/Done Snapshots

## Purpose
Owns operational task lifecycle in SQLite (`tasks`), enforces non-negotiable ADHD guardrails, and aggregates `TodayDashboardResponse` and `DoneListResponse` directly from SQLite so Track A stays decoupled from Track B.

## Invariants
- `realistic_minutes = est_minutes + buffer_minutes` on every `TaskOut`.
- Max 3 active (`todo` / `in_progress`) Top-3 tasks: creating or updating with `is_top3=True` demotes the oldest (`updated_at ASC, rowid ASC`) active Top-3 task(s).
- At most 1 active `is_quick_win=True` task; setting one clears others. If none is flagged, `build_today_dashboard` surfaces the active task with the lowest `est_minutes` (tiebreak `created_at ASC`) without mutating SQLite.
- Empty `first_step` on creation defaults to `Spend 2 minutes starting: {title}`.
- `complete_task` sets `status='done'`, `completed_at=utc_now`, and clears `is_top3` and `is_quick_win`.
- `build_done_list` returns ONLY completed tasks, completed focus sessions, and calendar events for the requested date (never incomplete/todo tasks).
