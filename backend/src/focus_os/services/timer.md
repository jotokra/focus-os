# `timer.py` — Pomodoro & Body Double Focus Sessions

## Purpose
Manages single-active focus sessions in SQLite (`focus_sessions`), micro-step check-ins, and completion linking back to `tasks`.

## Invariants
- Starting a new session cleanly marks any prior `active` session as `cancelled` (`completed_at=now`), guaranteeing at most one active session at any moment.
- If `task_id` is supplied, validates task existence and backfills `task_title` and `current_step` from the task when omitted.
- `complete_session` marks the linked task `done` (clearing `is_top3` and `is_quick_win`) when `mark_task_done=True`.
