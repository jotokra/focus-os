"""Tests for Track A: tasks, ADHD invariants, focus timer/SSE, A4 approvals, dashboards, MCP."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.mcp_server.server import create_mcp_server
from focus_os.services.tasks import today_utc_date


def _parse_tool_result(result: Any) -> Any:
    """Extract JSON payload from FastMCP ToolResult."""
    if hasattr(result, "structured_content") and result.structured_content is not None:
        sc = result.structured_content
        if isinstance(sc, dict) and set(sc.keys()) == {"result"}:
            return sc["result"]
        return sc
    content = result.content if hasattr(result, "content") else result
    if isinstance(content, list) and content:
        text = getattr(content[0], "text", None)
        if text is not None:
            return json.loads(text)
    return content


def _parse_resource_text(result: Any) -> str:
    """Extract text payload from FastMCP ResourceResult."""
    contents = result.contents if hasattr(result, "contents") else result
    if isinstance(contents, list) and contents:
        first = contents[0]
        content = getattr(first, "content", None)
        if content is not None:
            return str(content)
        text = getattr(first, "text", None)
        if text is not None:
            return str(text)
    return str(contents)


def test_task_crud_and_adhd_defaults(client: TestClient) -> None:
    created = client.post(
        "/api/v1/tasks",
        json={"title": "Pay electric bill", "est_minutes": 10, "buffer_minutes": 5},
    )
    assert created.status_code == 201
    task = created.json()
    assert task["realistic_minutes"] == 15
    assert task["first_step"] == "Spend 2 minutes starting: Pay electric bill"
    assert task["status"] == "todo"
    assert task["completed_at"] is None

    listed = client.get("/api/v1/tasks")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    patched = client.patch(
        f"/api/v1/tasks/{task['id']}",
        json={"est_minutes": 20, "buffer_minutes": 10, "status": "in_progress"},
    )
    assert patched.status_code == 200
    updated = patched.json()
    assert updated["realistic_minutes"] == 30
    assert updated["status"] == "in_progress"

    archived = client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "archived"})
    assert archived.status_code == 200
    assert client.get("/api/v1/tasks").json() == []
    assert len(client.get("/api/v1/tasks?include_archived=true").json()) == 1
    assert len(client.get("/api/v1/tasks?status=archived").json()) == 1

    completed = client.post(f"/api/v1/tasks/{task['id']}/complete")
    assert completed.status_code == 200
    done = completed.json()
    assert done["status"] == "done"
    assert done["completed_at"] is not None
    assert done["is_top3"] is False
    assert done["is_quick_win"] is False

    deleted = client.delete(f"/api/v1/tasks/{task['id']}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "id": task["id"]}

    assert client.delete(f"/api/v1/tasks/{task['id']}").status_code == 404
    assert client.patch("/api/v1/tasks/missing", json={"title": "x"}).status_code == 404
    assert client.post("/api/v1/tasks/missing/complete").status_code == 404


def test_top3_cap_demotes_oldest_active_task(client: TestClient) -> None:
    ids: list[str] = []
    for idx in range(4):
        resp = client.post(
            "/api/v1/tasks",
            json={"title": f"Top task {idx}", "is_top3": True},
        )
        assert resp.status_code == 201
        ids.append(resp.json()["id"])

    tasks = {t["id"]: t for t in client.get("/api/v1/tasks").json()}
    active_top3 = [
        t for t in tasks.values() if t["is_top3"] and t["status"] in ("todo", "in_progress")
    ]
    assert len(active_top3) == 3
    assert tasks[ids[0]]["is_top3"] is False
    assert tasks[ids[1]]["is_top3"] is True
    assert tasks[ids[2]]["is_top3"] is True
    assert tasks[ids[3]]["is_top3"] is True

    # Promoting the first task back demotes the next oldest (ids[1]).
    promoted = client.patch(f"/api/v1/tasks/{ids[0]}", json={"is_top3": True})
    assert promoted.status_code == 200
    tasks = {t["id"]: t for t in client.get("/api/v1/tasks").json()}
    assert sum(1 for t in tasks.values() if t["is_top3"]) == 3
    assert tasks[ids[0]]["is_top3"] is True
    assert tasks[ids[1]]["is_top3"] is False


def test_quick_win_single_flag_and_dashboard_auto_select(client: TestClient) -> None:
    t_long = client.post("/api/v1/tasks", json={"title": "Long task", "est_minutes": 45}).json()
    t_short = client.post("/api/v1/tasks", json={"title": "Short task", "est_minutes": 5}).json()
    t_med = client.post("/api/v1/tasks", json={"title": "Med task", "est_minutes": 15}).json()

    # No explicit quick win: dashboard picks lowest est_minutes without mutating DB.
    dash = client.get("/api/v1/dashboard/today").json()
    assert dash["quick_win"]["id"] == t_short["id"]
    persisted = {t["id"]: t for t in client.get("/api/v1/tasks").json()}
    assert all(not t["is_quick_win"] for t in persisted.values())

    # Explicitly flagging one clears the previous one.
    client.patch(f"/api/v1/tasks/{t_long['id']}", json={"is_quick_win": True})
    client.patch(f"/api/v1/tasks/{t_med['id']}", json={"is_quick_win": True})
    persisted = {t["id"]: t for t in client.get("/api/v1/tasks").json()}
    assert persisted[t_long["id"]]["is_quick_win"] is False
    assert persisted[t_med["id"]]["is_quick_win"] is True
    assert client.get("/api/v1/dashboard/today").json()["quick_win"]["id"] == t_med["id"]


def test_timer_lifecycle_single_active_and_sse(client: TestClient) -> None:
    # SSE returns null payload when no session is active.
    empty_sse = client.get("/api/v1/timer/stream?max_events=1")
    assert empty_sse.status_code == 200
    assert "text/event-stream" in empty_sse.headers["content-type"]
    assert "event: timer\ndata: null" in empty_sse.text

    task = client.post(
        "/api/v1/tasks",
        json={"title": "Write report", "first_step": "Open draft", "is_top3": True},
    ).json()

    assert client.post("/api/v1/timer/start", json={"task_id": "nonexistent"}).status_code == 404

    s1 = client.post(
        "/api/v1/timer/start",
        json={"task_id": task["id"], "mode": "pomodoro", "duration_minutes": 25},
    )
    assert s1.status_code == 201
    s1_data = s1.json()
    assert s1_data["status"] == "active"
    assert s1_data["task_title"] == "Write report"
    assert s1_data["current_step"] == "Open draft"

    # Starting s2 cancels s1 cleanly so at most 1 session is active.
    s2 = client.post(
        "/api/v1/timer/start",
        json={"task_id": task["id"], "mode": "body_double", "duration_minutes": 15},
    )
    assert s2.status_code == 201
    s2_id = s2.json()["id"]
    active = client.get("/api/v1/timer/active").json()
    assert active["id"] == s2_id

    checked = client.post(
        f"/api/v1/timer/{s2_id}/checkin",
        json={"note": "Outlined section 1", "step_done": True, "next_step": "Write intro"},
    )
    assert checked.status_code == 200
    assert checked.json()["current_step"] == "Write intro"
    assert len(checked.json()["checkins"]) == 1

    # SSE emits active session JSON snapshot deterministically with max_events=1.
    active_sse = client.get("/api/v1/timer/stream?max_events=1")
    assert active_sse.status_code == 200
    assert "event: timer" in active_sse.text
    data_line = next(
        line.removeprefix("data: ")
        for line in active_sse.text.splitlines()
        if line.startswith("data: ")
    )
    assert json.loads(data_line)["id"] == s2_id

    done_session = client.post(
        f"/api/v1/timer/{s2_id}/complete",
        json={"outcome": "Drafted intro", "mark_task_done": True},
    )
    assert done_session.status_code == 200
    assert done_session.json()["status"] == "completed"
    assert client.get("/api/v1/timer/active").json() is None

    # Linked task is now done and cleared of Top-3.
    tasks = client.get("/api/v1/tasks").json()
    linked = next(t for t in tasks if t["id"] == task["id"])
    assert linked["status"] == "done"
    assert linked["is_top3"] is False

    assert client.post("/api/v1/timer/missing/checkin", json={"note": "hi"}).status_code == 404
    assert client.post("/api/v1/timer/missing/complete", json={}).status_code == 404


def test_done_list_zero_todos_invariant_and_dashboard_counts(
    client: TestClient,
    db: Database,
) -> None:
    today = today_utc_date()

    # Open/todo and in_progress tasks must NEVER appear in Done List.
    open_task = client.post("/api/v1/tasks", json={"title": "Still open task"}).json()
    client.patch(f"/api/v1/tasks/{open_task['id']}", json={"status": "in_progress"})

    finished = client.post("/api/v1/tasks", json={"title": "Finished task"}).json()
    client.post(f"/api/v1/tasks/{finished['id']}/complete")

    # Seed a calendar event for today and one for another date.
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO calendar_cache (
                id, title, start_at, end_at, all_day, location, source, notes, updated_at
            )
            VALUES (?, ?, ?, ?, 0, ?, 'manual', '', ?)
            """,
            (
                "cal_today",
                "Dentist checkup",
                f"{today}T09:00:00Z",
                f"{today}T10:00:00Z",
                "Clinic",
                f"{today}T08:00:00Z",
            ),
        )
        conn.execute(
            """
            INSERT INTO calendar_cache (
                id, title, start_at, end_at, all_day, location, source, notes, updated_at
            )
            VALUES (?, ?, ?, ?, 0, '', 'manual', '', ?)
            """,
            (
                "cal_other",
                "Other day event",
                "2020-01-01T09:00:00Z",
                "2020-01-01T10:00:00Z",
                "2020-01-01T08:00:00Z",
            ),
        )

    # Complete one focus session and leave another cancelled.
    s_done = client.post("/api/v1/timer/start", json={"task_title": "Deep work"}).json()
    client.post(f"/api/v1/timer/{s_done['id']}/complete", json={"outcome": "Shipped module"})
    # Start a session then cancel it by starting another.
    s_cancel = client.post("/api/v1/timer/start", json={"task_title": "Cancelled work"}).json()
    s_active = client.post("/api/v1/timer/start", json={"task_title": "Active work"}).json()
    assert s_cancel["id"] != s_active["id"]

    # Add a pending approval.
    client.post(
        "/api/v1/approvals",
        json={"kind": "email_cancel", "title": "Cancel gym email"},
    )

    done_resp = client.get(f"/api/v1/dashboard/done?date={today}")
    assert done_resp.status_code == 200
    done = done_resp.json()
    titles = {item["title"] for item in done["items"]}
    assert titles == {"Finished task", "Deep work", "Dentist checkup"}
    assert "Still open task" not in titles
    assert "Cancelled work" not in titles
    assert "Active work" not in titles
    assert "Other day event" not in titles
    assert done["count"] == 3

    dash = client.get(f"/api/v1/dashboard/today?date={today}").json()
    assert dash["done_today_count"] == 3
    assert dash["pending_approvals_count"] == 1
    assert len(dash["calendar"]) == 1
    assert dash["active_session"]["id"] == s_active["id"]


def test_approvals_a4_audit_log_and_double_decide_conflict(client: TestClient) -> None:
    created = client.post(
        "/api/v1/approvals",
        json={
            "kind": "ebay_listing",
            "title": "List mechanical keyboard",
            "summary": "Draft eBay listing awaiting approval",
            "payload": {"price_eur": 80},
            "preview_paths": ["Inbox-eBay/kb.jpg"],
        },
    )
    assert created.status_code == 201
    item = created.json()
    assert item["status"] == "pending"
    assert item["executed_at"] is None
    assert len(item["audit_log"]) == 1
    assert item["audit_log"][0]["action"] == "created"

    pending = client.get("/api/v1/approvals?status=pending&kind=ebay_listing").json()
    assert len(pending) == 1

    decided = client.post(
        f"/api/v1/approvals/{item['id']}/decide",
        json={
            "decision": "approved",
            "notes": "Lowered reserve price",
            "edited_payload": {"price_eur": 75},
        },
    )
    assert decided.status_code == 200
    approved = decided.json()
    assert approved["status"] == "approved"
    assert approved["executed_at"] is None  # Never auto-executes external actions.
    assert approved["payload"] == {"price_eur": 75}
    assert approved["decision_notes"] == "Lowered reserve price"
    assert len(approved["audit_log"]) == 2
    assert approved["audit_log"][1]["action"] == "approved"
    assert approved["audit_log"][1]["payload_edited"] is True

    # Double-decide MUST fail with 409 Conflict.
    second = client.post(
        f"/api/v1/approvals/{item['id']}/decide",
        json={"decision": "rejected", "notes": "Changed mind"},
    )
    assert second.status_code == 409
    assert (
        client.post("/api/v1/approvals/missing/decide", json={"decision": "approved"}).status_code
        == 404
    )


@pytest.mark.asyncio
async def test_mcp_core_tools_and_resources(
    test_settings: Settings,
    db: Database,
    client: TestClient,
) -> None:
    mcp = create_mcp_server(db, test_settings)

    tools = await mcp.list_tools()
    tool_names = {tool.name for tool in tools}
    assert {
        "focus_health",
        "get_today_dashboard",
        "get_done_list",
        "manage_task",
        "start_or_checkin_focus",
        "list_pending_approvals",
        "decide_approval",
    }.issubset(tool_names)

    resources = await mcp.list_resources()
    resource_uris = {str(res.uri) for res in resources}
    assert {"focus://today", "focus://done/today"}.issubset(resource_uris)

    # Create, promote, quick-win, list via manage_task.
    created_res = _parse_tool_result(
        await mcp.call_tool(
            "manage_task",
            {"action": "create", "title": "MCP task", "est_minutes": 12, "buffer_minutes": 3},
        )
    )
    task_id = created_res["id"]
    assert created_res["realistic_minutes"] == 15

    promoted_res = _parse_tool_result(
        await mcp.call_tool("manage_task", {"action": "promote_top3", "task_id": task_id})
    )
    assert promoted_res["is_top3"] is True

    qw_res = _parse_tool_result(
        await mcp.call_tool("manage_task", {"action": "set_quick_win", "task_id": task_id})
    )
    assert qw_res["is_quick_win"] is True

    list_res = _parse_tool_result(await mcp.call_tool("manage_task", {"action": "list"}))
    assert any(item["id"] == task_id for item in list_res)

    # Focus session start -> active -> checkin -> complete (mark_task_done=True).
    started = _parse_tool_result(
        await mcp.call_tool(
            "start_or_checkin_focus",
            {"action": "start", "task_id": task_id, "mode": "body_double", "duration_minutes": 20},
        )
    )
    session_id = started["id"]

    active = _parse_tool_result(await mcp.call_tool("start_or_checkin_focus", {"action": "active"}))
    assert active["id"] == session_id

    _parse_tool_result(
        await mcp.call_tool(
            "start_or_checkin_focus",
            {
                "action": "checkin",
                "session_id": session_id,
                "note": "Halfway done",
                "next_step": "Wrap up",
            },
        )
    )
    completed = _parse_tool_result(
        await mcp.call_tool(
            "start_or_checkin_focus",
            {
                "action": "complete",
                "session_id": session_id,
                "outcome": "Finished cleanly",
                "mark_task_done": True,
            },
        )
    )
    assert completed["status"] == "completed"

    # Approvals via MCP.
    appr = client.post(
        "/api/v1/approvals",
        json={"kind": "document_filing", "title": "File tax receipt"},
    ).json()
    pending = _parse_tool_result(
        await mcp.call_tool("list_pending_approvals", {"kind": "document_filing"})
    )
    assert len(pending) == 1
    assert pending[0]["id"] == appr["id"]

    decided = _parse_tool_result(
        await mcp.call_tool(
            "decide_approval",
            {"approval_id": appr["id"], "decision": "rejected", "notes": "Wrong folder"},
        )
    )
    assert decided["status"] == "rejected"

    # Dashboards & resources reflect latest state.
    today_tool = _parse_tool_result(await mcp.call_tool("get_today_dashboard", {}))
    done_tool = _parse_tool_result(await mcp.call_tool("get_done_list", {}))
    assert done_tool["count"] == 2  # task + focus_session
    assert today_tool["done_today_count"] == 2

    today_res_json = json.loads(_parse_resource_text(await mcp.read_resource("focus://today")))
    done_res_json = json.loads(_parse_resource_text(await mcp.read_resource("focus://done/today")))
    assert today_res_json["done_today_count"] == 2
    assert done_res_json["count"] == 2

    # Clean delete via manage_task.
    del_res = _parse_tool_result(
        await mcp.call_tool("manage_task", {"action": "delete", "task_id": task_id})
    )
    assert del_res == {"deleted": True, "id": task_id}
