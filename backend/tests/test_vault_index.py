"""Tests for Vault incremental indexing, FTS5 safety, hybrid search, path jail, and MCP tools."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.mcp_server.server import create_mcp_server
from focus_os.services.vault import VaultService, embed_text


def test_incremental_reindex_skips_ignored_dirs_and_prunes_deleted(
    tmp_vault: Path, db: Database, test_settings: Settings
) -> None:
    # Add ignored directories and malformed YAML note.
    (tmp_vault / ".git").mkdir()
    (tmp_vault / ".git" / "config.md").write_text("# secret", encoding="utf-8")
    (tmp_vault / ".trash").mkdir()
    (tmp_vault / ".trash" / "old.md").write_text("# trashed", encoding="utf-8")
    (tmp_vault / "node_modules").mkdir()
    (tmp_vault / "node_modules" / "pkg.md").write_text("# dep", encoding="utf-8")
    (tmp_vault / "HowTo" / "bad-yaml.md").write_text(
        "---\ntags: [unclosed\nstatus: broken: :\n---\n# Malformed Frontmatter\nBody text here.\n",
        encoding="utf-8",
    )

    svc = VaultService(db, test_settings)
    stats1 = svc.reindex()
    assert stats1.indexed_count == 3
    assert stats1.updated_count == 3
    assert stats1.removed_count == 0

    # Second run without changes must skip re-embedding/re-indexing.
    stats2 = svc.reindex()
    assert stats2.indexed_count == 3
    assert stats2.updated_count == 0
    assert stats2.removed_count == 0

    # Touching mtime without changing content should also avoid re-indexing.
    target = tmp_vault / "HowTo" / "homelab-setup.md"
    now = time.time() + 10
    os.utime(target, (now, now))
    stats3 = svc.reindex()
    assert stats3.updated_count == 0

    # Modifying content triggers re-index of only that note.
    target.write_text(target.read_text(encoding="utf-8") + "\nUpdated line.\n", encoding="utf-8")
    os.utime(target, (now + 10, now + 10))
    stats4 = svc.reindex()
    assert stats4.updated_count == 1

    # Deleting a note prunes it from both vault_index and vault_fts.
    (tmp_vault / "HowTo" / "bad-yaml.md").unlink()
    stats5 = svc.reindex()
    assert stats5.indexed_count == 2
    assert stats5.removed_count == 1
    with db.connect() as conn:
        fts_count = int(conn.execute("SELECT COUNT(*) FROM vault_fts").fetchone()[0])
    assert fts_count == 2


def test_search_auto_indexes_punctuation_safe_and_modes(
    client: TestClient, tmp_vault: Path
) -> None:
    (tmp_vault / "HowTo" / "docker-guide.md").write_text(
        "---\ntags: [docker, mini]\n---\n"
        "# Container Orchestration\n\n"
        "Running containers with compose-v2: restart policies and backups.\n",
        encoding="utf-8",
    )

    # Search auto-indexes when vault_index is empty.
    resp = client.get(
        "/api/v1/vault/search",
        params={"q": 'homelab: "wireguard"? focus-local!', "mode": "fts"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_indexed"] == 3
    assert data["mode"] == "fts"
    assert any(h["rel_path"] == "HowTo/homelab-setup.md" for h in data["hits"])

    # Pure punctuation must not crash FTS5.
    punct = client.get("/api/v1/vault/search", params={"q": '--- ::: ??? "()*"', "mode": "fts"})
    assert punct.status_code == 200
    assert punct.json()["hits"] == []

    # Semantic mode matches stem/char-ngram overlap locally.
    sem = client.get(
        "/api/v1/vault/search",
        params={"q": "containerized backup orchestration", "mode": "semantic"},
    )
    assert sem.status_code == 200
    assert sem.json()["hits"]
    assert sem.json()["hits"][0]["rel_path"] == "HowTo/docker-guide.md"

    # Hybrid RRF returns combined hits.
    hyb = client.get(
        "/api/v1/vault/search",
        params={"q": "wireguard overlay focus", "mode": "hybrid", "limit": 5},
    )
    assert hyb.status_code == 200
    hits = hyb.json()["hits"]
    assert hits
    assert hits[0]["rel_path"] == "HowTo/homelab-setup.md"
    assert hits[0]["score"] > 0

    # Local embeddings are deterministic and L2-normalized.
    vec_a = embed_text("ADHD focus cockpit second brain")
    vec_b = embed_text("ADHD focus cockpit second brain")
    assert len(vec_a) == 128
    assert vec_a == vec_b
    norm_sq = sum(v * v for v in vec_a)
    assert abs(norm_sq - 1.0) < 1e-4


def test_path_jail_blocks_traversal_skip_dirs_and_escaping_symlinks(
    client: TestClient, tmp_vault: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "secret.md"
    outside.write_text("# Top Secret", encoding="utf-8")
    escape_link = tmp_vault / "escape.md"
    escape_link.symlink_to(outside)

    bad_paths = [
        "../secret.md",
        "HowTo/../../secret.md",
        "/etc/passwd",
        ".obsidian/workspace.json",
        ".git/config",
        "escape.md",
    ]
    for path in bad_paths:
        r_read = client.get("/api/v1/vault/note", params={"path": path})
        assert r_read.status_code == 400, f"expected 400 reading {path}, got {r_read.status_code}"
        r_app = client.post(
            "/api/v1/vault/append",
            json={"rel_path": path, "markdown": "should fail"},
        )
        assert r_app.status_code == 400, f"expected 400 appending {path}, got {r_app.status_code}"

    # Missing legitimate note returns 404.
    assert client.get("/api/v1/vault/note", params={"path": "Inbox/nope.md"}).status_code == 404


def test_atomic_append_creates_parents_inserts_under_heading_and_reindexes(
    client: TestClient,
) -> None:
    # Create a brand new nested note.
    created = client.post(
        "/api/v1/vault/append",
        json={
            "rel_path": "Projects/FocusOS/notes.md",
            "markdown": "- Initial architecture idea",
            "heading": "Log",
        },
    )
    assert created.status_code == 200
    assert "## Log" in created.json()["content"]
    assert "- Initial architecture idea" in created.json()["content"]

    # Append again under existing heading on Daily note with Done Today section.
    appended = client.post(
        "/api/v1/vault/append",
        json={
            "rel_path": "Daily/2026-12-29.md",
            "markdown": "- Added vault semantic embeddings.",
            "heading": "Done Today",
        },
    )
    assert appended.status_code == 200
    content = appended.json()["content"]
    assert "Shipped Phase 3 tests for life ops." in content
    assert "Added vault semantic embeddings." in content

    # Immediately searchable without manual reindex.
    search = client.get("/api/v1/vault/search", params={"q": "semantic embeddings", "mode": "fts"})
    assert search.status_code == 200
    assert any(h["rel_path"] == "Daily/2026-12-29.md" for h in search.json()["hits"])


@pytest.mark.asyncio
async def test_brain_mcp_tools_and_recent_resource(
    db: Database, test_settings: Settings
) -> None:
    mcp = create_mcp_server(db, test_settings)
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    expected = {
        "focus_health",
        "vault_search",
        "vault_read_note",
        "vault_append_note",
        "vault_reindex",
        "capture_brain_dump",
        "sync_calendar_events",
        "trigger_workflow",
    }
    assert expected.issubset(tool_names)

    reindex_res = await mcp.call_tool("vault_reindex", {})
    assert reindex_res.structured_content is not None
    assert reindex_res.structured_content["indexed_count"] == 2

    search_res = await mcp.call_tool(
        "vault_search", {"query": "wireguard", "mode": "hybrid", "limit": 5}
    )
    assert search_res.structured_content is not None
    assert search_res.structured_content["hits"][0]["rel_path"] == "HowTo/homelab-setup.md"

    read_res = await mcp.call_tool("vault_read_note", {"path": "HowTo/homelab-setup.md"})
    assert read_res.structured_content is not None
    assert "Homelab Remote Access" in read_res.structured_content["title"]

    append_res = await mcp.call_tool(
        "vault_append_note",
        {"path": "Inbox/mcp-note.md", "markdown": "Captured via MCP tool."},
    )
    assert append_res.structured_content is not None
    assert append_res.structured_content["rel_path"] == "Inbox/mcp-note.md"

    resources = await mcp.list_resources()
    assert any(str(r.uri) == "focus://vault/recent" for r in resources)
    recent_payload = await mcp.read_resource("focus://vault/recent")
    recent_text = recent_payload.contents[0].content
    recent_items = json.loads(recent_text)
    assert isinstance(recent_items, list)
    assert len(recent_items) == 3
    assert recent_items[0]["rel_path"] == "Inbox/mcp-note.md"
