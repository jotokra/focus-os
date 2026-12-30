# Focus OS — Architecture & Phased Plan

> **Companion Prompt:** [SUPERPROMPT.md](./SUPERPROMPT.md)

## 1. System Architecture

```mermaid
flowchart LR
    subgraph Clients["Your Devices (Desktop, Laptop, Mobile)"]
        Web["Flutter Web / Multi-Platform App"]
        Obs["Obsidian\n(Plain Markdown Vault)"]
        Agents["AI Agents\n(MCP Streamable HTTP / stdio)"]
    end

    subgraph Server["Self-Hosted Focus OS Server (127.0.0.1:7892)"]
        Proxy["Optional Local HTTPS Proxy\n(Caddy / Nginx)"]
        API["FastAPI REST + SSE\n(/api/v1/*)"]
        MCP["FastMCP Server\n(/mcp + stdio)"]
        Domain["Focus OS Domain Core\n(Tasks, Brain Dump, Timer, Triage, A4 Gate)"]
        DB["SQLite (WAL)\nState + FTS5 + Local Embeddings"]
        Vault["Obsidian-Compatible Vault\n(Daily / Inbox / Focus/*)"]
        N8N["Optional n8n Scheduler\n(Phase 2+ Rituals & Drop-Zones)"]
    end

    Web --> Proxy
    Agents --> Proxy
    Proxy --> API
    Proxy --> MCP
    API --> Domain
    MCP --> Domain
    Domain --> DB
    Domain <--> Vault
    Obs <--> Vault
    N8N <--> API
```

## 2. Unified Data & Second-Brain Contract (V1–V4)

- **Vault (`FOCUS_VAULT_PATH`):** Reads all Markdown notes (skipping `.obsidian/`, `.trash/`, `.git/`). Writes atomically only into `Daily/`, `Inbox/`, `Focus/Documents/`, and `Focus/eBay/`.
- **SQLite (`data/focus_os.db`, WAL mode):** `tasks`, `brain_dumps`, `focus_sessions`, `calendar_cache`, `vault_index`, `vault_fts` (FTS5), `approval_items` (`A4` gate), `intake_media` (Phase 3–4 dedupe), and `workflow_runs`.

## 3. MCP-First Surface

Exposes **14 typed MCP tools** and **3 read-only `focus://` resources** (`focus://today`, `focus://done/today`, `focus://vault/recent`) over both Streamable HTTP (`/mcp`) and local `stdio` (`uv run focus-os-mcp`). Full auto-exported contracts live in `docs/contracts/openapi.json` and `docs/contracts/mcp-tools.json`.

## 4. Phased Roadmap

- **Phase 0–1 (Shipped — V1):** Today Dashboard (2-Min Quick Win, Top 3 cap, Calendar Timeline, Pomodoro/Body Double timer, Did-Do Done List), Brain Dump → Plan, Hybrid `~/Vault/` Search + MCP Server, `A4` Approval Queue, WCAG AA tested Flutter Web PWA.
- **Phase 2 (`n8n` Daily Rituals):** 8 AM Morning Briefing, 8 PM Did-Do wrap-up, on-demand subscription ("ADHD Tax") audit, mobile push nudges.
- **Phase 3 (Documents Photo Drop-Zone):** Phone photo album → multi-page grouping → deskew + crisp B&W OCR PDF → organized filing + Scary-Letter deadline & 2-min Step 1 card.
- **Phase 4 (eBay Photo Drop-Zone):** Phone photo album → deterministic lighting/crop polish (no generative defect-hiding) → AI listing draft → 1-tap `A4` Approve & Publish.
- **Phase 5 (Native Packaging):** Native macOS, Windows, Linux, Android, and iOS Flutter builds.
