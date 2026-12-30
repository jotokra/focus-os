# `vault.py` — Incremental Vault Indexer, Hybrid Search & Path-Jailed Writer

## Purpose
Non-destructively indexes `*.md` notes under `settings.vault_path` (skipping `.obsidian/`, `.trash/`, `.git/`, and `node_modules/`), provides offline-capable hybrid search (`fts` + local semantic cosine via RRF), and exposes safe path-jailed read/append operations.

## Key Design Decisions
- **Incremental indexing:** Compares `mtime` first (skipping unchanged reads) and then `sha256` before re-parsing/re-embedding; prunes deleted notes from both `vault_index` and `vault_fts`.
- **Deterministic local embeddings:** 128-dim L2-normalized signed-hash vector over word tokens, lightweight stems, and char 3-grams (`blake2b`) stored in `vault_index.embedding_json` — zero external ML downloads.
- **FTS5 punctuation safety:** Sanitizes queries into quoted prefix tokens joined by `OR`, preventing SQLite `MATCH` syntax crashes on `-`, `:`, `?`, or quotes.
- **Path jail & atomic writes:** Resolves paths via `Path.resolve()` and rejects `..`, absolute paths, null bytes, restricted directories, and escaping symlinks with `ValueError` (HTTP 400). Writes via temp file in the same directory + `os.fsync` + `os.replace`, then immediately re-indexes the updated note.
