---
id: p1-01
title: Tasks (Top 3, Quick Win), Pomodoro/Body Double, Done List, Approvals, and Core MCP
status: done
lane: done
parent: root
depends_on: [p0-02]
parallel_safe: true
---
Implement `services/{tasks,timer,approvals}.py`, `routers/{tasks,timer,approvals,dashboard}.py`, `mcp_server/tools_core.py`, sibling `.md` docs, and `tests/test_tasks_timer_mcp.py`.
Enforce ADHD invariants: max 3 Top-3 tasks, single 2-min Quick Win, buffered realistic time estimates, zero to-dos in Done List, and mandatory A4 approval workflow.
