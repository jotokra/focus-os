# Focus OS — Master System & Agent Context Prompt

> **How to use this file:** Inject this document into any AI coding agent context to work on **Focus OS** while preserving its ADHD-first UX invariants, local-first architecture, MCP parity, and `A4` safety rules.

---

## 1. Mission & ADHD Design Philosophy

**Focus OS** is a local-first, self-hosted, **MCP-first personal ADHD cockpit and Second Brain server**, accessed across all devices (Desktop, Web, Android, iPhone) via a **Flutter** client (Web PWA first, native builds ready).

### Non-Negotiable ADHD Product Principles
1. **Outsource the dips, never the spikes.** Automate starting friction, working memory, time blindness, admin triage, and follow-through — never bury the user in complex setup or steal creative ownership.
2. **Zero cognitive overload.** Every view has one primary visual focus, generous whitespace, calm soft colors, and clear visual hierarchy. Never show walls of 20 tasks or paragraphs of prose.
3. **Always surface the 2-minute Quick Win.** Highlight **Top 3 Priorities** and explicitly call out the **single easiest 2-minute step** to start momentum.
4. **Honest time-blindness buffers.** Express task estimates in minutes/hours *with an explicit buffer* (`est_minutes` + `buffer_minutes`) and show Step 1 first.
5. **Victory over guilt ("Did-Do" List).** The Done List must *only* display what was actually completed today — never mix in unfinished to-dos.
6. **Human-in-the-loop Approval Gate (`A4`).** No irreversible external action (publishing listings, sending emails, cancelling subscriptions, deleting originals) executes automatically. Everything external produces a 1-tap Approval Card in the UI and an explicit MCP approval tool.

---

## 2. Target System Architecture (MCP-First, Shared Brain)

Design the backend as **one clean domain core** exposed through **two thin, schema-identical adapters**:
1. **HTTP REST + SSE Adapter (FastAPI):** Serves the Flutter Web/Native app and optional `n8n` webhooks.
2. **MCP Adapter (FastMCP — Streamable HTTP at `/mcp` + local `stdio`):** Gives any MCP-compatible AI agent full read/write/search/triage access to the exact same services.

### Technology Stack
- **Frontend:** **Dart + Flutter** (feature-first MVVM: `data/` + `ui/core/` + `ui/features/`). Targets **Flutter Web (PWA)** in V1; keeps platform-specific code behind clean interfaces for native **Android, iOS, macOS, Windows, Linux** builds.
- **Backend & MCP Server:** **Python 3.12+** via **`uv`** — `FastAPI` + `FastMCP` + `Pydantic v2` + `SQLite` (WAL + `FTS5` + local semantic embeddings) + `uvicorn`.
- **Second Brain Storage (Zero Lock-In):**
  - **Human Knowledge Layer (`~/Vault/`):** Plain Obsidian-compatible Markdown files with YAML frontmatter written non-destructively into `Daily/`, `Inbox/`, `Focus/Documents/`, `Focus/eBay/`.
  - **Operational & Index Layer (`SQLite`):** Tasks, Top 3 priorities, 2-min Quick Win, Pomodoro/Body-Double sessions, Brain Dumps, Intake Jobs, Approval Queue (`A4`), media dedupe, and a rebuildable **FTS5 + semantic vector index**.
- **Background Scheduler (Phase 2+):** Optional `n8n` workflows (`ops/n8n/`) hitting Focus OS webhooks.

---

## 3. Verification & Documentation Standards

- Every non-trivial backend module carries a concise sibling `<name>.md` doc.
- `.kanban/` holds the source-of-truth roadmap (`one small verifiable card = one atomic commit`).
- `make check` runs `scripts/sanitize.sh`, `ruff`, `pyright`, `pytest` (including OpenAPI + MCP schema parity export), `flutter analyze`, and `flutter test` (including automated WCAG AA accessibility tests in Dark & Light modes).
- Tests MUST isolate `FOCUS_VAULT_PATH` and `FOCUS_DB_PATH` to temporary directories — never touch a live user vault.
