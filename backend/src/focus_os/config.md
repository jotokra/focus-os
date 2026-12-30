# `config.py` — Runtime Configuration Contract

## Purpose
Loads typed environment configuration for Focus OS using `pydantic-settings` with the `FOCUS_` prefix (plus optional repo-root `.env`, gitignored).

## Key Invariants
- Never hardcode API keys or secrets. `gemini_api_key` and `n8n_webhook_secret` default to `None` and are supplied at runtime via your secret manager or local `.env`.
- `db_path` defaults to `<repo>/data/focus_os.db`; `vault_path` defaults to `~/Vault`; `static_dir` defaults to `<repo>/frontend/build/web`.
- Tests MUST call `clear_settings_cache()` (or instantiate `Settings(...)` directly with `tmp_path`) so real user files in `~/Vault/` and `data/` are never touched.
