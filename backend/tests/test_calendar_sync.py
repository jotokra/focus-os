"""Tests for calendar cache sync, RFC 5545 ICS parsing, workflow triggers, and MCP tools."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.mcp_server.server import create_mcp_server
from focus_os.services.calendar import parse_ics_events

SAMPLE_ICS = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "PRODID:-//Focus OS//Test//EN\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-folded-001\r\n"
    "DTSTART:20261230T140000Z\r\n"
    "DTEND:20261230T153000Z\r\n"
    "SUMMARY:Deep Work: Focus OS Phase 1\r\n"
    " Rehearsal & Review\r\n"
    "LOCATION:Home Office\\, Mini\r\n"
    "DESCRIPTION:Line 1\\nLine 2\\; verify parity\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-allday-002\r\n"
    "DTSTART;VALUE=DATE:20261231\r\n"
    "SUMMARY:Year-End Reset Day\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-tz-003\r\n"
    "DTSTART;TZID=America/New_York:20261230T100000\r\n"
    "DURATION:PT45M\r\n"
    "SUMMARY:Dentist Call\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)


def test_parse_ics_handles_folded_lines_all_day_tz_and_duration() -> None:
    events = parse_ics_events(SAMPLE_ICS)
    assert len(events) == 3

    ev1 = events[0]
    assert ev1.id == "ics-evt-folded-001"
    assert ev1.title == "Deep Work: Focus OS Phase 1Rehearsal & Review"
    assert ev1.start_at == "2026-12-30T14:00:00Z"
    assert ev1.end_at == "2026-12-30T15:30:00Z"
    assert ev1.all_day is False
    assert ev1.location == "Home Office, Mini"
    assert ev1.notes == "Line 1\nLine 2; verify parity"

    ev2 = events[1]
    assert ev2.all_day is True
    assert ev2.start_at == "2026-12-31T00:00:00Z"
    assert ev2.end_at == "2027-01-01T00:00:00Z"

    ev3 = events[2]
    # 10:00 EST (UTC-5) -> 15:00Z, duration 45m -> 15:45Z.
    assert ev3.start_at == "2026-12-30T15:00:00Z"
    assert ev3.end_at == "2026-12-30T15:45:00Z"


def test_calendar_sync_replace_source_and_date_filter(client: TestClient) -> None:
    # Seed manual event.
    r_manual = client.post(
        "/api/v1/calendar/sync",
        json={
            "events": [
                {
                    "title": "Manual Standup",
                    "start_at": "2026-12-30T09:00:00Z",
                    "end_at": "2026-12-30T09:30:00Z",
                    "source": "manual",
                }
            ]
        },
    )
    assert r_manual.status_code == 200
    assert r_manual.json()["synced"] == 1

    # Sync ICS events via endpoint.
    r_ics = client.post("/api/v1/calendar/sync-ics", json={"ics_text": SAMPLE_ICS})
    assert r_ics.status_code == 200
    assert r_ics.json()["synced"] == 3

    # Query 1-day window for 2026-12-30 -> 3 events ordered by start_at ASC.
    r_day = client.get("/api/v1/calendar/events", params={"date": "2026-12-30", "days": 1})
    assert r_day.status_code == 200
    titles = [e["title"] for e in r_day.json()]
    assert titles == [
        "Manual Standup",
        "Deep Work: Focus OS Phase 1Rehearsal & Review",
        "Dentist Call",
    ]

    # Replace manual source only -> ICS events remain intact.
    r_replace = client.post(
        "/api/v1/calendar/sync",
        json={
            "replace_source": "manual",
            "events": [
                {
                    "title": "Updated Standup",
                    "start_at": "2026-12-30T08:30:00Z",
                    "end_at": "2026-12-30T09:00:00Z",
                    "source": "manual",
                }
            ],
        },
    )
    assert r_replace.status_code == 200
    r_all = client.get("/api/v1/calendar/events")
    assert r_all.status_code == 200
    all_titles = {e["title"] for e in r_all.json()}
    assert "Manual Standup" not in all_titles
    assert "Updated Standup" in all_titles
    assert "Year-End Reset Day" in all_titles

    # Invalid date returns 400.
    assert client.get("/api/v1/calendar/events", params={"date": "not-a-date"}).status_code == 400


def test_workflows_builtin_and_n8n_offline_failure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Built-in reindex_vault.
    r_reindex = client.post("/api/v1/workflows/trigger", json={"workflow_name": "reindex_vault"})
    assert r_reindex.status_code == 200
    data = r_reindex.json()
    assert data["status"] == "completed"
    assert data["result"]["indexed_count"] == 2

    # Built-in sync_calendar_ics.
    r_sync = client.post(
        "/api/v1/workflows/trigger",
        json={"workflow_name": "sync_calendar_ics", "params": {"ics_text": SAMPLE_ICS}},
    )
    assert r_sync.status_code == 200
    assert r_sync.json()["status"] == "completed"
    assert r_sync.json()["result"]["synced"] == 3

    # Unknown workflow forwards to n8n webhook and records failed status cleanly if unreachable.
    def _offline(*_args: object, **_kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("n8n down")

    monkeypatch.setattr(httpx, "post", _offline)
    r_ext = client.post(
        "/api/v1/workflows/trigger",
        json={"workflow_name": "nightly-digest", "params": {"force": True}},
    )
    assert r_ext.status_code == 200
    assert r_ext.json()["status"] == "failed"
    assert "error" in r_ext.json()["result"]


@pytest.mark.asyncio
async def test_calendar_and_workflow_mcp_tools(db: Database, test_settings: Settings) -> None:
    mcp = create_mcp_server(db, test_settings)
    sync_res = await mcp.call_tool(
        "sync_calendar_events",
        {
            "events": [
                {
                    "title": "MCP Synced Block",
                    "start_at": "2026-12-30T16:00:00Z",
                    "end_at": "2026-12-30T17:00:00Z",
                    "source": "mcp",
                }
            ]
        },
    )
    assert sync_res.structured_content is not None
    assert sync_res.structured_content["synced"] == 1

    wf_res = await mcp.call_tool("trigger_workflow", {"workflow_name": "reindex_vault"})
    assert wf_res.structured_content is not None
    assert wf_res.structured_content["status"] == "completed"
    assert wf_res.structured_content["trigger_source"] == "mcp"
