"""Tests for brain-dump heuristic triage, Vault Inbox capture, Top-3 cap, and AI fallback."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.mcp_server.server import create_mcp_server
from focus_os.models import BrainDumpCreate
from focus_os.services.brain_dump import BrainDumpService


def test_brain_dump_heuristic_creates_vault_note_and_enforces_top3_and_quick_win_caps(
    client: TestClient, tmp_vault: Path, db: Database
) -> None:
    raw = (
        "- URGENT: Pay electricity bill today!\n"
        "- Call vet about vaccine appointment\n"
        "- Text Alex to confirm dinner\n"
        "- Draft quarterly project report\n"
        "- Organize cables under desk\n"
        "- Submit tax receipt before deadline\n"
    )
    resp = client.post(
        "/api/v1/brain-dumps",
        json={
            "raw_text": raw,
            "source": "web",
            "auto_create_tasks": True,
            "save_to_vault": True,
        },
    )
    assert resp.status_code == 201
    dump = resp.json()
    assert dump["provider_used"] == "heuristic"
    assert len(dump["suggestions"]) == 6
    assert len(dump["created_tasks"]) == 6
    assert dump["quick_win_step"]
    assert dump["vault_path"] is not None
    assert dump["vault_path"].startswith("Inbox/")

    saved_file = tmp_vault / dump["vault_path"]
    assert saved_file.is_file()
    saved_text = saved_file.read_text(encoding="utf-8")
    assert saved_text.startswith("---\n")
    assert "Pay electricity bill today" in saved_text

    # Verify max 3 Top-3 and exactly 1 Quick Win, plus buffered time estimates (>=5m buffer).
    top3 = [t for t in dump["created_tasks"] if t["is_top3"]]
    qw = [t for t in dump["created_tasks"] if t["is_quick_win"]]
    assert len(top3) == 3
    assert len(qw) == 1
    assert all(t["buffer_minutes"] >= 5 for t in dump["created_tasks"])
    assert all(
        t["realistic_minutes"] == t["est_minutes"] + t["buffer_minutes"]
        for t in dump["created_tasks"]
    )
    # Shortest/easiest item ("Text Alex...") should be the Quick Win.
    assert "Text Alex" in qw[0]["title"]

    # Second brain dump MUST NOT exceed active Top-3 cap (3) or active Quick Win cap (1).
    resp2 = client.post(
        "/api/v1/brain-dumps",
        json={
            "raw_text": (
                "Urgent: fix broken server, pay rent, cancel old subscription, email client"
            ),
            "source": "mobile",
            "auto_create_tasks": True,
            "save_to_vault": True,
        },
    )
    assert resp2.status_code == 201
    with db.connect() as conn:
        active_top3 = int(
            conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE is_top3 = 1 AND status IN ('todo', 'in_progress')"
            ).fetchone()[0]
        )
        active_qw = int(
            conn.execute(
                "SELECT COUNT(*) FROM tasks "
                "WHERE is_quick_win = 1 AND status IN ('todo', 'in_progress')"
            ).fetchone()[0]
        )
    assert active_top3 == 3
    assert active_qw == 1

    # GET /api/v1/brain-dumps lists newest first with hydrated tasks.
    listed = client.get("/api/v1/brain-dumps", params={"limit": 10})
    assert listed.status_code == 200
    items = listed.json()
    assert len(items) == 2
    assert items[0]["source"] == "mobile"
    assert items[1]["source"] == "web"
    assert len(items[1]["created_tasks"]) == 6


def test_brain_dump_auto_create_false_and_llm_fallback(
    tmp_path: Path, tmp_vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = Settings(
        db_path=tmp_path / "fallback.db",
        vault_path=tmp_vault,
        static_dir=tmp_path / "no_static",
        llm_provider="anthropic_proxy",
        llm_proxy_url="http://127.0.0.1:9/unreachable",
        llm_timeout_seconds=0.5,
    )
    database = Database(cfg.db_path)
    database.init_schema()

    def _boom(*_args: object, **_kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "post", _boom)

    svc = BrainDumpService(database, cfg)
    out = svc.create_dump(
        BrainDumpCreate(
            raw_text="Need to buy milk and also need to schedule dentist appointment.",
            source="cli",
            auto_create_tasks=False,
            save_to_vault=False,
        )
    )
    assert out.provider_used == "heuristic"
    assert out.vault_path is None
    assert out.created_tasks == []
    assert len(out.suggestions) >= 2


@pytest.mark.asyncio
async def test_capture_brain_dump_mcp_tool(db: Database, test_settings: Settings) -> None:
    mcp = create_mcp_server(db, test_settings)
    res = await mcp.call_tool(
        "capture_brain_dump",
        {
            "text": "- Check inbox\n- Urgent: submit invoice today",
            "source": "mcp",
            "auto_create_tasks": True,
            "save_to_vault": True,
        },
    )
    assert res.structured_content is not None
    payload = res.structured_content
    assert payload["provider_used"] == "heuristic"
    assert len(payload["created_tasks"]) == 2
    assert payload["vault_path"].startswith("Inbox/")
