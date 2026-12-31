"""REST + MCP contract parity tests and deterministic contract artifact export."""

from __future__ import annotations

import json
from pathlib import Path

from focus_os.app import create_app
from focus_os.config import REPO_ROOT, Settings

EXPECTED_MCP_TOOLS = {
    "focus_health",
    "get_today_dashboard",
    "get_done_list",
    "manage_task",
    "start_or_checkin_focus",
    "list_pending_approvals",
    "decide_approval",
    "vault_search",
    "vault_read_note",
    "vault_append_note",
    "vault_reindex",
    "capture_brain_dump",
    "sync_calendar_events",
    "trigger_workflow",
    "run_ritual",
    "list_ritual_schedules",
    "update_ritual_schedule",
    "list_workflow_runs",
    "retry_workflow_run",
    "sync_email_messages",
    "get_adhd_tax_report",
    "queue_next_cancellation_draft",
    "list_documents",
    "get_document",
    "ingest_document_files",
    "sync_document_dropzone",
    "list_resale_listings",
    "draft_resale_from_files",
    "sync_ebay_dropzone",
    "publish_resale_listing",
}

EXPECTED_MCP_RESOURCES = {
    "focus://today",
    "focus://done/today",
    "focus://vault/recent",
    "focus://briefing/latest",
    "focus://documents/recent",
    "focus://ebay/recent",
}

EXPECTED_API_PATHS = {
    "/healthz",
    "/api/v1/dashboard/today",
    "/api/v1/dashboard/done",
    "/api/v1/tasks",
    "/api/v1/tasks/{task_id}",
    "/api/v1/tasks/{task_id}/complete",
    "/api/v1/timer/start",
    "/api/v1/timer/active",
    "/api/v1/timer/{session_id}/checkin",
    "/api/v1/timer/{session_id}/complete",
    "/api/v1/timer/stream",
    "/api/v1/approvals",
    "/api/v1/approvals/{approval_id}/decide",
    "/api/v1/vault/reindex",
    "/api/v1/vault/search",
    "/api/v1/vault/note",
    "/api/v1/vault/append",
    "/api/v1/brain-dumps",
    "/api/v1/calendar/events",
    "/api/v1/calendar/sync",
    "/api/v1/calendar/sync-ics",
    "/api/v1/workflows/trigger",
    "/api/v1/rituals/schedules",
    "/api/v1/rituals/schedules/{workflow_name}",
    "/api/v1/rituals/run/{workflow_name}",
    "/api/v1/rituals/runs",
    "/api/v1/rituals/runs/{run_id}/retry",
    "/api/v1/rituals/briefings/latest",
    "/api/v1/rituals/briefings",
    "/api/v1/rituals/adhd-tax",
    "/api/v1/rituals/adhd-tax/queue-next",
    "/api/v1/rituals/adhd-tax/{finding_id}/keep",
    "/api/v1/rituals/test-notify",
    "/api/v1/emails",
    "/api/v1/emails/sync",
    "/api/v1/documents",
    "/api/v1/documents/{doc_id}",
    "/api/v1/documents/{doc_id}/pdf",
    "/api/v1/documents/{doc_id}/preview",
    "/api/v1/documents/ingest",
    "/api/v1/documents/sync-inbox",
    "/api/v1/ebay/listings",
    "/api/v1/ebay/listings/{listing_id}",
    "/api/v1/ebay/ingest",
    "/api/v1/ebay/listings/{listing_id}/approve-publish",
    "/api/v1/ebay/listings/{listing_id}/reject",
    "/api/v1/ebay/listings/{listing_id}/photos/{kind}/{index}",
    "/api/v1/ebay/sync-inbox",
}


async def test_rest_and_mcp_contract_parity(test_settings: Settings) -> None:
    app = create_app(test_settings)
    openapi = app.openapi()
    paths = set(openapi["paths"].keys())
    missing_paths = EXPECTED_API_PATHS - paths
    assert not missing_paths, f"Missing REST paths: {sorted(missing_paths)}"

    mcp = app.state.mcp
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    missing_tools = EXPECTED_MCP_TOOLS - tool_names
    assert not missing_tools, f"Missing MCP tools: {sorted(missing_tools)}"

    resources = await mcp.list_resources()
    resource_uris = {str(r.uri) for r in resources}
    missing_resources = EXPECTED_MCP_RESOURCES - resource_uris
    assert not missing_resources, f"Missing MCP resources: {sorted(missing_resources)}"


async def test_end_to_end_brain_dump_surfaces_on_today_dashboard(test_settings: Settings) -> None:
    from fastapi.testclient import TestClient

    app = create_app(test_settings)
    with TestClient(app) as client:
        dump_resp = client.post(
            "/api/v1/brain-dumps",
            json={
                "raw_text": (
                    "- Call dentist to book checkup (5 min)\n"
                    "- Prepare quarterly tax receipts for accountant\n"
                    "- Reply to Alex about Friday architecture review\n"
                    "- Buy coffee beans"
                ),
                "source": "web",
                "auto_create_tasks": True,
                "save_to_vault": True,
            },
        )
        assert dump_resp.status_code == 201
        dump_data = dump_resp.json()
        assert len(dump_data["created_tasks"]) >= 3
        assert dump_data["vault_path"]

        today_resp = client.get("/api/v1/dashboard/today")
        assert today_resp.status_code == 200
        today = today_resp.json()
        assert 1 <= len(today["top3"]) <= 3
        assert today["quick_win"] is not None

        # Complete quick win -> appears on Done List, zero open tasks in Done List
        qw_id = today["quick_win"]["id"]
        done_resp = client.post(f"/api/v1/tasks/{qw_id}/complete")
        assert done_resp.status_code == 200

        done_list = client.get("/api/v1/dashboard/done").json()
        assert done_list["count"] >= 1
        assert any(item["title"] == today["quick_win"]["title"] for item in done_list["items"])

        # Saved Inbox dump is immediately searchable in Vault
        search = client.get(
            "/api/v1/vault/search", params={"q": "dentist", "mode": "hybrid"}
        ).json()
        assert any(hit["rel_path"] == dump_data["vault_path"] for hit in search["hits"])


async def test_export_contract_manifests(test_settings: Settings) -> None:
    """Export deterministic OpenAPI and MCP manifests into docs/contracts/."""
    app = create_app(test_settings)
    contracts_dir: Path = REPO_ROOT / "docs" / "contracts"
    contracts_dir.mkdir(parents=True, exist_ok=True)

    openapi_path = contracts_dir / "openapi.json"
    openapi_path.write_text(
        json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    mcp = app.state.mcp
    tools = await mcp.list_tools()
    resources = await mcp.list_resources()
    mcp_manifest = {
        "server": "focus-os",
        "transport": ["streamable-http:/mcp", "stdio:focus-os-mcp"],
        "tools": sorted(
            [
                {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.parameters,
                }
                for t in tools
            ],
            key=lambda x: x["name"],
        ),
        "resources": sorted(
            [
                {
                    "uri": str(r.uri),
                    "name": r.name,
                    "description": r.description or "",
                }
                for r in resources
            ],
            key=lambda x: x["uri"],
        ),
    }
    mcp_path = contracts_dir / "mcp-tools.json"
    mcp_path.write_text(
        json.dumps(mcp_manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    assert openapi_path.is_file()
    assert mcp_path.is_file()


def test_mcp_http_accepts_no_trailing_slash(test_settings: Settings) -> None:
    from fastapi.testclient import TestClient

    app = create_app(test_settings)
    with TestClient(app) as client:
        resp = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "contract-test", "version": "1.0"},
                },
            },
            headers={
                "Accept": "application/json, text/event-stream",
            },
        )
        assert resp.status_code == 200
        assert "focus-os" in resp.text

