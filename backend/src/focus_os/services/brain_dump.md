# `brain_dump.py` — Brain Dump Capture & Pluggable ADHD Triage

## Purpose
Turns unstructured brain-dump text into a saved Vault `Inbox/` capture note, a structured triage summary, and ADHD-ready tasks in SQLite (`tasks` table) while enforcing active Top-3 (max 3) and Quick Win (max 1) caps.

## Key Design Decisions
- **Offline-first heuristic parser:** Splits bullets, checkboxes, numbered lists, sentences, and action-verb clauses; estimates realistic duration + ~33% buffer (minimum 5 min); picks up to 3 urgent/important Top-3 items and 1 easiest Quick Win with a concrete 2-minute `first_step`.
- **Pluggable AI with graceful fallback:** Supports `anthropic_proxy`, `gemini`, `auto`, and `heuristic` (`settings.llm_provider`). Any HTTP error, timeout, missing key, or invalid JSON payload falls back cleanly to `heuristic`.
- **Non-colliding Inbox notes:** Writes `Inbox/YYYY-MM-DD_HHMM_<slug>.md` (suffixing a short dump ID only if an identical filename already exists in the same minute) via `VaultService.append_note()` so it is immediately indexed.
- **Direct SQL task creation:** Inserts straight into `tasks` (no cross-track import from `services/tasks.py`) while respecting existing active Top-3 and Quick Win counts.
