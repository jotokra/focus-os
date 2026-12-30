# `models.py` — Shared Pydantic v2 Domain & API Contract

## Purpose
Single source of truth for all request/response schemas shared across FastAPI routers, FastMCP tools, SQLite service adapters, and Flutter client DTOs.

## Key ADHD & Safety Invariants
- `TaskOut` always computes `realistic_minutes = est_minutes + buffer_minutes` so time-blindness buffers are first-class everywhere.
- `DoneListResponse` exclusively models finished/completed records (`DoneItem`) — never unfinished tasks.
- `ApprovalOut` models the mandatory `A4` approval gate for external actions (Phase 2–4 email cancellations, document filings, eBay listings).
