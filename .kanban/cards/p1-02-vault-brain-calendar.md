---
id: p1-02
title: Incremental ~/Vault/ indexer (FTS5 + embeddings), Brain Dump triage, Calendar sync, and Brain MCP
status: done
lane: done
parent: root
depends_on: [p0-02]
parallel_safe: true
---
Implement `services/{vault,brain_dump,calendar}.py`, `routers/{vault,brain_dump,calendar}.py`, `mcp_server/tools_brain.py`, sibling `.md` docs, and unit tests (`test_vault_index.py`, `test_brain_dump.py`, `test_calendar_sync.py`) covering hybrid FTS5+semantic Vault search, safe path-jailed writes, AI/heuristic Brain Dump triage, and Google Calendar timeline sync.
