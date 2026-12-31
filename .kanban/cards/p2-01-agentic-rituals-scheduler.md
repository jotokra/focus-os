---
id: p2-01
title: Built-in agentic ritual scheduler, daily briefings, ADHD tax audit, push nudges, and MCP tools
status: done
lane: done
parent: root
depends_on: [p1-07]
parallel_safe: true
---
Implement in-process asyncio `RitualScheduler` (5-field cron, missed-run catch-up, idempotent slot keys, agentic error/recovery logging), `RitualsService` (`morning_briefing`, `evening_done_list`, `adhd_tax_audit` with one-at-a-time A4 cancellation drafts), `NotificationService` (ntfy + Telegram), `EmailService` (REST/MCP sync + optional IMAP pull), REST router `/api/v1/rituals/*` + `/api/v1/emails/*`, FastMCP `tools_rituals.py`, and full pytest coverage.
