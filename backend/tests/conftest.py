"""Shared pytest fixtures using isolated temp SQLite DB and fixture Vault."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from focus_os.app import create_app
from focus_os.config import Settings
from focus_os.db import Database


@pytest.fixture()
def tmp_vault(tmp_path: Path) -> Path:
    """Create a realistic isolated Obsidian-compatible fixture vault (never touches ~/Vault)."""
    vault = tmp_path / "Vault"
    (vault / "Daily").mkdir(parents=True)
    (vault / "Inbox").mkdir(parents=True)
    (vault / "HowTo").mkdir(parents=True)
    (vault / ".obsidian").mkdir(parents=True)
    (vault / ".obsidian" / "workspace.json").write_text('{"ignored": true}', encoding="utf-8")

    (vault / "HowTo" / "homelab-setup.md").write_text(
        "---\ntags: [networking, homelab, vpn]\nstatus: active\n---\n"
        "# Homelab Remote Access\n\n"
        "Use `https://focus.local` over your private WireGuard overlay.\n",
        encoding="utf-8",
    )
    (vault / "Daily" / "2026-12-29.md").write_text(
        "# 2026-12-29\n\n## Done Today\n- Shipped Phase 3 tests for life ops.\n",
        encoding="utf-8",
    )
    return vault


@pytest.fixture()
def test_settings(tmp_path: Path, tmp_vault: Path) -> Settings:
    """Return Settings isolated to temporary directories with heuristic LLM provider."""
    return Settings(
        db_path=tmp_path / "focus_os_test.db",
        vault_path=tmp_vault,
        static_dir=tmp_path / "no_static",
        llm_provider="heuristic",
        scheduler_enabled=False,
        documents_output_dir=tmp_path / "documents_out",
        documents_inbox_dir=tmp_path / "documents_inbox",
        ebay_output_dir=tmp_path / "ebay_out",
        ebay_inbox_dir=tmp_path / "ebay_inbox",
        ebay_sandbox=True,
        ebay_access_token=None,
    )


@pytest.fixture()
def db(test_settings: Settings) -> Database:
    """Initialized SQLite WAL database for unit tests."""
    database = Database(test_settings.db_path)
    database.init_schema()
    return database


@pytest.fixture()
def client(test_settings: Settings) -> Iterator[TestClient]:
    """FastAPI TestClient with lifespan active."""
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client
