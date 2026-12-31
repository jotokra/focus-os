<p align="center">
  <img src="docs/assets/hero-banner.svg" alt="Focus OS — Calm, local-first ADHD cockpit and Obsidian Second Brain with MCP" width="100%" />
</p>

<p align="center">
  <a href="https://jotokra.github.io/focus-os/"><strong>Try the Live Product Page &amp; 30-Second Interactive Demo →</strong></a>
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-58A889?style=flat-square" />
  <img alt="Frontend: Flutter" src="https://img.shields.io/badge/frontend-Flutter_Web_+_Native-4B8F78?style=flat-square" />
  <img alt="Backend: FastAPI + FastMCP" src="https://img.shields.io/badge/backend-FastAPI_%2B_FastMCP-E9A64C?style=flat-square" />
  <img alt="Brain: Obsidian Markdown + SQLite" src="https://img.shields.io/badge/brain-Obsidian_Markdown_%2B_SQLite-667872?style=flat-square" />
</p>

---

## The 15-Second Version

**Your ADHD brain is great at ideas. Terrible at holding 40 open tabs.**

Most productivity apps punish ADHD brains with endless lists, guilt red badges, and fake "5-minute" estimates. **Focus OS** flips the script — **outsource the dips, keep the spikes**:

1. **One 2-Minute Quick Win** — Always highlights the single easiest first step so starting doesn't feel like climbing a wall.
2. **Top 3 Only (Hard Cap)** — Never stares back at you with 47 overdue items.
3. **Honest Time Buffers** — Every task displays realistic duration (`20m · 15+5m buf`) to fight time blindness.
4. **Brain Dump → Plan** — Talk or type messy. Focus OS extracts Top 3 + Step 1 and saves your raw dump to your Obsidian `Inbox/`.
5. **"Did-Do" Done List** — Celebrates *only* what you finished today. **Zero to-dos allowed on this screen.**
6. **One Shared Brain (Obsidian + Flutter + MCP)** — Plain Markdown notes in your vault + SQLite `FTS5`/semantic search + **30 MCP tools** so every AI agent shares your exact context.

> **Works 100% offline with zero API keys.** AI triage works right out of the box with a fast local heuristic parser, and upgrades smoothly when you add Gemini or an Anthropic-compatible endpoint.

---

## Why People with ADHD Stick With It

| ADHD Friction | What Focus OS Does Instead |
| :--- | :--- |
| **Starting paralysis** | Surfaces one highlighted **2-Min Quick Win** + 1-tap launch into a Pomodoro or **Body-Double** check-in timer |
| **Working-memory overload** | Caps priorities at **Top 3**; parks everything else out of sight until you want it |
| **40 mental tabs at once** | Voice or text **Brain Dump** captures the mess in 5 seconds and turns it into a calm plan |
| **End-of-day guilt spiral** | **Did-Do List** lists only finished tasks, completed focus sessions, and calendar wins |
| **Scattered notes & lock-in** | Supercharges your existing **Obsidian Markdown vault** — never traps your notes in a proprietary database |
| **Scary AI automations** | Built-in **`A4` Approval Gate** — AI drafts external actions; *you* tap **Approve** or **Reject** |

---

## Start in 3 Commands

> **Requirements:** Python 3.12+ with [`uv`](https://docs.astral.sh/uv/) (and [Flutter](https://flutter.dev/) if building/editing the UI).

```bash
# 1. Clone and install backend dependencies
git clone https://github.com/jotokra/focus-os.git && cd focus-os
make sync

# 2. Build the Flutter Web cockpit (skip if running API/MCP only)
make build-web

# 3. Start Focus OS locally
make dev
```

Open **`http://127.0.0.1:7892`** in any browser (desktop or mobile), or build native apps directly from the same Flutter codebase:

```bash
make build-macos    # Native macOS app (frontend/build/macos/Build/Products/Release/)
make build-android  # Native Android APK (frontend/build/app/outputs/flutter-apk/app-release.apk)
```

In native apps, tap the **Server Settings** icon in the top bar to point the client at your home server URL (with optional LAN/VPN local-CA HTTPS support) and verify `/healthz` in one tap. Copy `.env.example` to `.env` to configure your Obsidian vault path, calendar `.ics` feed, push nudges, or LLM provider.

---

## Connect Any AI Agent (MCP-First)

Focus OS exposes **30 typed MCP tools** and **6 live `focus://` resources** (`focus://today`, `focus://done/today`, `focus://vault/recent`, `focus://briefing/latest`, `focus://documents/recent`, `focus://ebay/recent`) over **both** transports:

- **Streamable HTTP (remote devices / LAN / VPN):** `http://127.0.0.1:7892/mcp` *(or `https://focus.local/mcp` behind Caddy)*
- **Local `stdio` (same machine):**

```json
{
  "mcpServers": {
    "focus-os": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/focus-os/backend", "focus-os-mcp"]
    }
  }
}
```

<details>
<summary><strong>See all 30 MCP tools</strong></summary>

- **Core & Dashboard:** `get_today_dashboard` · `get_done_list` · `manage_task` · `start_or_checkin_focus` · `focus_health`
- **Brain Dump & Vault:** `capture_brain_dump` · `vault_search` · `vault_read_note` · `vault_append_note` · `vault_reindex` · `sync_calendar_events`
- **Agentic Rituals & ADHD Tax:** `run_ritual` · `list_ritual_schedules` · `update_ritual_schedule` · `list_workflow_runs` · `retry_workflow_run` · `sync_email_messages` · `get_adhd_tax_report` · `queue_next_cancellation_draft`
- **Documents & Scary-Letter OCR:** `list_documents` · `get_document` · `ingest_document_files` · `sync_document_dropzone`
- **eBay / Resale Drop-Zone (`A4` Gated):** `list_resale_listings` · `draft_resale_from_files` · `sync_ebay_dropzone` · `publish_resale_listing`
- **Safety (`A4`) & Webhooks:** `list_pending_approvals` · `decide_approval` · `trigger_workflow`

Full auto-exported schemas live in [`docs/contracts/mcp-tools.json`](docs/contracts/mcp-tools.json) and [`docs/contracts/openapi.json`](docs/contracts/openapi.json).

</details>

---

## Architecture at a Glance

```mermaid
flowchart LR
    UI["Flutter App\n(Web PWA · Desktop · Mobile)"] --> API["FastAPI REST + SSE\n/api/v1/*"]
    Agents["AI Agents\n(Antigravity · Claude · Cursor)"] --> MCP["FastMCP Server\n/mcp + stdio"]
    API --> Core["Focus OS Core\nTasks · Timer · Brain Dump · A4 Gate"]
    MCP --> Core
    Core --> DB["SQLite (WAL)\nState + FTS5 + Local Vectors"]
    Core <--> Vault["Obsidian Markdown Vault\nDaily/ · Inbox/ · Notes"]
    Obs["Obsidian App"] <--> Vault
```

- **Accessibility-first UI:** Tested automatically against WCAG 2.1 AA contrast, 48×48dp tap targets, screen-reader `Semantics`, `liveRegion` status announcements, 200% text scaling, and reduced motion in both Dark and Warm-Light modes (`frontend/test/a11y_test.dart`).
- **Agent-ready repo:** Includes `AGENTS.md`, per-file `<module>.md` docs, `.kanban/` atomic roadmap cards, and one deterministic check command: `make check`.

---

## Roadmap

- [x] **V1 (Shipped):** Today Dashboard (2-Min Quick Win, Top 3 cap, Calendar Timeline, Pomodoro/Body Double, Did-Do List), Brain Dump → Plan, Hybrid Obsidian Vault Search, MCP Server, `A4` Approval Queue, WCAG AA tested Flutter Web PWA.
- [x] **V2 (Shipped):** Built-in agentic ritual scheduler (missed-run catch-up + automatic retry + MCP recovery), 8 AM Morning Briefing, 8 PM Did-Do recap, one-at-a-time ADHD Tax subscription audit → `A4` cancellation drafts, ntfy & Telegram push nudges (plus optional `n8n` webhook compatibility).
- [x] **V3 (Shipped):** Documents Photo Drop-Zone — snap/upload paper letters → OpenCV shadow-free crisp B&W scan + multi-page searchable OCR PDF → organized `<Year>/<Category>/` filing + plain-language Scary-Letter summary, deadline, 2-min Step 1, Vault note, and low-confidence `A4` review.
- [x] **V4 (Shipped):** Resale / eBay Photo Drop-Zone — drop item photos → deterministic lighting/white-balance/clarity polish (never redrawing flaws, Before/After preview) → AI/offline listing draft & comps → Vault note → mandatory 1-tap `A4` Approve & Publish via eBay Sell/Inventory REST API (`EBAY_DE` sandbox/prod).
- [x] **V5 (Shipped):** Native multi-platform Flutter packaging — persistent Server Connection Settings with `/healthz` tester & opt-in LAN/VPN self-signed TLS, cross-platform `file_selector` & `url_launcher`, Apple Privacy Manifests & sandbox entitlements, Android user-CA config, local macOS `.app` & Android `.apk` builds, plus `.github/workflows/release-apps.yml` for Web, Android, macOS, Windows, and Linux artifacts.

---

## Verify Everything Locally

```bash
make check   # sanitize tripwire + ruff + pyright + pytest + flutter analyze + flutter test
```

## License

[MIT](LICENSE) — build it, fork it, adapt it to your own brain.
