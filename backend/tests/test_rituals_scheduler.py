"""Tests for Phase 2 rituals, cron scheduler, notifications, REST API, and MCP tools."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from focus_os.app import create_app
from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    ApprovalDecisionIn,
    CalendarEventIn,
    CalendarSyncRequest,
    EmailMessageIn,
    EmailSyncRequest,
    FocusSessionCompleteIn,
    FocusSessionStart,
    TaskCreate,
)
from focus_os.services.approvals import decide_approval, list_approvals
from focus_os.services.calendar import CalendarService
from focus_os.services.notifications import NotificationService
from focus_os.services.rituals import (
    execute_ritual,
    get_adhd_tax_report,
    get_latest_briefing,
    list_workflow_runs,
    mark_finding_kept,
    pull_imap_emails,
    queue_next_cancellation_draft,
    retry_workflow_run,
    sync_emails,
)
from focus_os.services.scheduler import (
    RitualScheduler,
    compute_next_run,
    most_recent_due_slot,
    validate_cron_expr,
)
from focus_os.services.tasks import complete_task, create_task
from focus_os.services.timer import complete_session, start_session

# ---------------------------------------------------------------------------
# Cron parsing, validation & catch-up slot evaluation
# ---------------------------------------------------------------------------


def test_cron_validation_accepts_valid_and_rejects_invalid() -> None:
    valid_exprs = (
        "0 8 * * 1-5",
        "*/15 9-17 * * *",
        "0 10 * * 0",
        "0 10 * * 7",
        "5,35 20 1,15 * 0,7",
    )
    for expr in valid_exprs:
        validate_cron_expr(expr)

    invalid_exprs = (
        "0 8 * *",
        "60 8 * * *",
        "0 24 * * *",
        "*/0 * * * *",
        "10-5 * * * *",
        "abc * * * *",
    )
    for bad in invalid_exprs:
        with pytest.raises(ValueError):
            validate_cron_expr(bad)


def test_cron_sunday_zero_and_seven_equivalent() -> None:
    saturday = datetime(2026, 12, 26, 23, 0, tzinfo=UTC)  # Saturday
    next_zero = compute_next_run("0 10 * * 0", saturday)
    next_seven = compute_next_run("0 10 * * 7", saturday)
    assert next_zero == datetime(2026, 12, 27, 10, 0, tzinfo=UTC)
    assert next_seven == next_zero


def test_most_recent_due_slot_catchup_window() -> None:
    # Wednesday 2026-12-30 at 08:45 UTC -> catches 08:00 within 180 min window
    late = datetime(2026, 12, 30, 8, 45, tzinfo=UTC)
    slot = most_recent_due_slot("0 8 * * 1-5", late, catchup_window_minutes=180)
    assert slot == datetime(2026, 12, 30, 8, 0, tzinfo=UTC)

    # Same morning, window too small -> None
    assert most_recent_due_slot("0 8 * * 1-5", late, catchup_window_minutes=30) is None

    # Saturday morning -> weekday ritual is NOT due
    saturday_morning = datetime(2026, 12, 26, 8, 15, tzinfo=UTC)
    assert most_recent_due_slot("0 8 * * 1-5", saturday_morning, catchup_window_minutes=180) is None


def test_compute_next_run_skips_weekend_for_weekday_cron() -> None:
    friday_after = datetime(2026, 12, 25, 8, 0, tzinfo=UTC)  # Friday 08:00
    next_slot = compute_next_run("0 8 * * 1-5", friday_after)
    assert next_slot == datetime(2026, 12, 28, 8, 0, tzinfo=UTC)  # Monday 08:00


# ---------------------------------------------------------------------------
# Scheduler idempotency & automatic retry
# ---------------------------------------------------------------------------


async def test_scheduler_catchup_and_slot_idempotency(
    db: Database,
    test_settings: Settings,
) -> None:
    scheduler = RitualScheduler(db, test_settings)
    # Wednesday 08:45 UTC -> catches missed 08:00 morning_briefing once
    now = datetime(2026, 12, 30, 8, 45, tzinfo=UTC)
    first_runs = await scheduler.tick(now=now)
    assert [r.workflow_name for r in first_runs] == ["morning_briefing"]
    assert first_runs[0].trigger_source == "scheduler"
    assert first_runs[0].status == "completed"

    # Second tick in same slot (or 10 minutes later still inside window) MUST NOT double-fire
    second_runs = await scheduler.tick(now=datetime(2026, 12, 30, 8, 55, tzinfo=UTC))
    assert second_runs == []

    # Evening slot at 20:05 fires evening_done_list only once
    evening_runs = await scheduler.tick(now=datetime(2026, 12, 30, 20, 5, tzinfo=UTC))
    assert [r.workflow_name for r in evening_runs] == ["evening_done_list"]
    assert await scheduler.tick(now=datetime(2026, 12, 30, 20, 10, tzinfo=UTC)) == []


async def test_scheduler_auto_retries_transient_failure(
    db: Database,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from focus_os.services import rituals as rituals_mod

    attempts: list[int] = []
    real_exec = rituals_mod._exec_morning_briefing

    def flaky_exec(database: Database, settings: Settings, date_str: str | None = None) -> Any:
        attempts.append(len(attempts) + 1)
        if len(attempts) < 2:
            raise RuntimeError("transient glitch")
        return real_exec(database, settings, date_str=date_str)

    monkeypatch.setattr(rituals_mod, "_exec_morning_briefing", flaky_exec)
    scheduler = RitualScheduler(db, test_settings)
    runs = await scheduler.tick(now=datetime(2026, 12, 30, 8, 5, tzinfo=UTC))
    assert len(runs) == 1
    assert runs[0].status == "completed"
    assert runs[0].attempt_count == 2
    assert len(attempts) == 2


# ---------------------------------------------------------------------------
# Morning briefing, degraded IMAP & Vault writes
# ---------------------------------------------------------------------------


def test_morning_briefing_empty_emails_writes_vault_and_honest_note(
    db: Database,
    test_settings: Settings,
    tmp_vault: Path,
) -> None:
    create_task(
        db,
        TaskCreate(
            title="Ship Phase 2 tests",
            is_top3=True,
            est_minutes=20,
            buffer_minutes=5,
            first_step="Open pytest file",
        ),
    )
    create_task(
        db,
        TaskCreate(
            title="Water desk plant",
            is_quick_win=True,
            est_minutes=2,
            buffer_minutes=0,
            first_step="Fill mug with water",
        ),
    )
    CalendarService(db, test_settings).sync_events(
        CalendarSyncRequest(
            events=[
                CalendarEventIn(
                    title="Design sync",
                    start_at="2026-12-30T10:00:00Z",
                    end_at="2026-12-30T10:30:00Z",
                )
            ]
        )
    )

    run = execute_ritual(
        db,
        test_settings,
        "morning_briefing",
        params={"date": "2026-12-30"},
    )
    assert run.status == "completed"
    assert run.result["vault_path"] == "Daily/2026-12-30.md"

    note_text = (tmp_vault / "Daily" / "2026-12-30.md").read_text(encoding="utf-8")
    assert "## Morning Briefing" in note_text
    assert "Water desk plant" in note_text
    assert "Ship Phase 2 tests" in note_text
    assert "Design sync" in note_text
    assert "No emails synced yet" in note_text

    briefing = get_latest_briefing(db, kind="morning_briefing")
    assert briefing is not None
    assert any("No emails synced yet" in n for n in briefing.degraded_notes)


def test_morning_briefing_with_emails_and_promises_and_degraded_imap(
    db: Database,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    synced = sync_emails(
        db,
        EmailSyncRequest(
            messages=[
                EmailMessageIn(
                    id="m1",
                    folder="inbox",
                    sender="Alex <alex@example.com>",
                    subject="Draft proposal review",
                    snippet="I'll send the updated slides by Friday morning.",
                    received_at="2026-12-30T07:30:00Z",
                    is_unread=True,
                ),
                EmailMessageIn(
                    id="m2",
                    folder="inbox",
                    sender="Ops <ops@example.com>",
                    subject="Weekly status",
                    snippet="All services nominal.",
                    received_at="2026-12-30T06:00:00Z",
                    is_unread=False,
                ),
            ]
        ),
    )
    assert len(synced) == 2
    by_id = {m.id: m for m in synced}
    assert by_id["m1"].has_promise is True
    assert "Friday" in by_id["m1"].promise_text
    assert by_id["m2"].has_promise is False

    # Simulate configured IMAP failing gracefully -> degraded run with recovery hint
    bad_settings = test_settings.model_copy(
        update={
            "imap_host": "imap.invalid.example",
            "imap_user": "user@example.com",
            "imap_password": "secret",
        }
    )

    def boom_imap(*_args: Any, **_kwargs: Any) -> Any:
        raise OSError("connection refused")

    monkeypatch.setattr("focus_os.services.rituals.imaplib.IMAP4_SSL", boom_imap)

    count, err = pull_imap_emails(db, bad_settings)
    assert count == 0
    assert err is not None and "connection refused" in err

    run = execute_ritual(db, bad_settings, "morning_briefing", params={"date": "2026-12-30"})
    assert run.status == "degraded"
    assert "IMAP" in run.error_detail
    assert run.recovery_hint != ""

    briefing = get_latest_briefing(db, kind="morning_briefing")
    assert briefing is not None
    assert "Draft proposal review" in briefing.markdown
    assert "### Open Promises" in briefing.markdown


# ---------------------------------------------------------------------------
# Evening Did-Do List — strictly zero open to-dos + sent emails
# ---------------------------------------------------------------------------


def test_evening_done_list_zero_todos_and_includes_sent_emails(
    db: Database,
    test_settings: Settings,
    tmp_vault: Path,
) -> None:
    open_task = create_task(db, TaskCreate(title="UNFINISHED_OPEN_TASK_DO_NOT_SHOW", is_top3=True))
    done_task = create_task(db, TaskCreate(title="Filed receipt archive"))
    complete_task(db, done_task.id)

    session = start_session(
        db,
        FocusSessionStart(task_title="Deep focus block", duration_minutes=25),
    )
    complete_session(db, session.id, FocusSessionCompleteIn(outcome="Shipped module"))

    today_str = datetime.now(UTC).strftime("%Y-%m-%d")
    sync_emails(
        db,
        EmailSyncRequest(
            messages=[
                EmailMessageIn(
                    id="sent_1",
                    folder="sent",
                    sender="me@example.com",
                    subject="Sent architecture summary",
                    snippet="Shared notes with the team.",
                    received_at=f"{today_str}T14:20:00Z",
                ),
                EmailMessageIn(
                    id="inbox_ignored",
                    folder="inbox",
                    sender="vendor@example.com",
                    subject="INBOX_ITEM_SHOULD_NOT_BE_IN_DONE",
                    snippet="Promo newsletter.",
                    received_at=f"{today_str}T15:00:00Z",
                ),
            ]
        ),
    )

    run = execute_ritual(db, test_settings, "evening_done_list", params={"date": today_str})
    assert run.status == "completed"

    briefing = get_latest_briefing(db, kind="evening_done_list")
    assert briefing is not None
    assert "Filed receipt archive" in briefing.markdown
    assert "Deep focus block" in briefing.markdown
    assert "Sent architecture summary" in briefing.markdown
    assert open_task.title not in briefing.markdown
    assert "INBOX_ITEM_SHOULD_NOT_BE_IN_DONE" not in briefing.markdown

    note_text = (tmp_vault / "Daily" / f"{today_str}.md").read_text(encoding="utf-8")
    assert "## Done Today" in note_text
    assert open_task.title not in note_text


# ---------------------------------------------------------------------------
# ADHD Tax Subscription Audit (one-at-a-time A4 flow + keep flag)
# ---------------------------------------------------------------------------


def test_adhd_tax_audit_extraction_totals_one_at_a_time_and_keep(
    db: Database,
    test_settings: Settings,
) -> None:
    sync_emails(
        db,
        EmailSyncRequest(
            messages=[
                EmailMessageIn(
                    id="sub_1",
                    folder="inbox",
                    sender="StreamBox Billing <billing@streambox.example>",
                    subject="Your monthly subscription receipt",
                    snippet="Thank you! Charged €15.99 monthly. Auto-renew active.",
                    received_at="2026-12-28T09:00:00Z",
                ),
                EmailMessageIn(
                    id="sub_2",
                    folder="inbox",
                    sender="CloudVault <invoices@cloudvault.example>",
                    subject="Annual renewal invoice",
                    snippet="Your annual plan renewed for 120.00 EUR per year.",
                    received_at="2026-12-27T09:00:00Z",
                ),
                EmailMessageIn(
                    id="sub_3",
                    folder="inbox",
                    sender="NoteFlow <noreply@noteflow.example>",
                    subject="Your free trial ends soon",
                    snippet="Upgrade to keep access after your trial period.",
                    received_at="2026-12-29T09:00:00Z",
                ),
                EmailMessageIn(
                    id="non_sub",
                    folder="inbox",
                    sender="Friend <friend@example.com>",
                    subject="Lunch tomorrow?",
                    snippet="Want to grab coffee around noon?",
                    received_at="2026-12-29T12:00:00Z",
                ),
            ]
        ),
    )

    run = execute_ritual(db, test_settings, "adhd_tax_audit")
    assert run.status == "completed"

    report = get_adhd_tax_report(db)
    assert report.total_findings == 3
    # StreamBox = 15.99/mo, CloudVault = 120/12 = 10.00/mo, NoteFlow = uncertain
    assert report.verified_monthly_total == pytest.approx(25.99)
    assert report.uncertain_count == 1
    assert report.pending_cancel_count == 1

    # One-at-a-time: ONLY the highest monthly bleed (StreamBox) got an A4 draft
    pending = list_approvals(db, status="pending", kind="email_cancel")
    assert len(pending) == 1
    assert "StreamBox" in pending[0].title
    assert pending[0].payload["to_email"] == "billing@streambox.example"

    # Calling queue_next_cancellation_draft again returns the SAME pending draft
    again = queue_next_cancellation_draft(db)
    assert again is not None and again.id == pending[0].id
    assert len(list_approvals(db, status="pending", kind="email_cancel")) == 1

    # Mark StreamBox as kept, reject its draft, then next draft should be CloudVault
    streambox = next(f for f in report.findings if "StreamBox" in f.vendor)
    kept = mark_finding_kept(db, streambox.id)
    assert kept.status == "kept"
    decide_approval(db, pending[0].id, ApprovalDecisionIn(decision="rejected", notes="Keeping it"))

    # Re-running audit must NOT re-flag StreamBox as detected
    execute_ritual(db, test_settings, "adhd_tax_audit")
    report_after = get_adhd_tax_report(db)
    streambox_after = next(f for f in report_after.findings if "StreamBox" in f.vendor)
    assert streambox_after.status == "kept"

    # Next pending cancellation draft is now CloudVault (10.00/mo)
    pending_after = list_approvals(db, status="pending", kind="email_cancel")
    assert len(pending_after) == 1
    assert "CloudVault" in pending_after[0].title


# ---------------------------------------------------------------------------
# Notifications (unconfigured, mocked ntfy + Telegram, error capture)
# ---------------------------------------------------------------------------


def test_notifications_unconfigured_returns_cleanly(test_settings: Settings) -> None:
    svc = NotificationService(test_settings)
    res = svc.send("Hello", "World")
    assert res.sent is False
    assert res.channels == []
    assert res.errors == []


def test_notifications_mocked_ntfy_and_telegram_dispatch(test_settings: Settings) -> None:
    recorded: list[tuple[str, dict[str, Any]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        recorded.append(
            (
                str(request.url),
                {
                    "headers": dict(request.headers),
                    "body": request.content.decode("utf-8"),
                },
            )
        )
        return httpx.Response(200, json={"ok": True})

    cfg = test_settings.model_copy(
        update={
            "ntfy_url": "https://ntfy.example.com/focus-os",
            "ntfy_token": "tok_test_123",
            "telegram_bot_token": "123456:TESTTOKEN",
            "telegram_chat_id": "999888",
        }
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = NotificationService(cfg, http_client=client).send(
            "Morning ✨", "Quick win ready", priority="high"
        )

    assert res.sent is True
    assert res.channels == ["ntfy", "telegram"]
    assert res.errors == []
    assert len(recorded) == 2

    ntfy_url, ntfy_req = recorded[0]
    assert ntfy_url == "https://ntfy.example.com/focus-os"
    assert ntfy_req["headers"]["authorization"] == "Bearer tok_test_123"
    assert ntfy_req["headers"]["priority"] == "4"
    assert ntfy_req["body"] == "Quick win ready"

    tg_url, tg_req = recorded[1]
    assert tg_url == "https://api.telegram.org/bot123456:TESTTOKEN/sendMessage"
    assert json.loads(tg_req["body"])["chat_id"] == "999888"


def test_notifications_captures_http_errors_without_raising(test_settings: Settings) -> None:
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="service unavailable")

    cfg = test_settings.model_copy(update={"ntfy_url": "https://ntfy.example.com/focus-os"})
    with httpx.Client(transport=httpx.MockTransport(failing_handler)) as client:
        res = NotificationService(cfg, http_client=client).send("Hi", "Test")

    assert res.sent is False
    assert res.channels == []
    assert len(res.errors) == 1
    assert "ntfy:" in res.errors[0]


# ---------------------------------------------------------------------------
# Retry workflow run helper
# ---------------------------------------------------------------------------


def test_retry_workflow_run_increments_attempt_count(
    db: Database,
    test_settings: Settings,
) -> None:
    first = execute_ritual(db, test_settings, "morning_briefing", params={"date": "2026-12-30"})
    assert first.attempt_count == 1
    assert first.trigger_source == "manual"

    retried = retry_workflow_run(db, test_settings, first.id)
    assert retried.id != first.id
    assert retried.trigger_source == "retry"
    assert retried.attempt_count == 2
    assert len(list_workflow_runs(db, limit=10)) == 2


# ---------------------------------------------------------------------------
# REST API surface
# ---------------------------------------------------------------------------


def test_rituals_and_emails_rest_endpoints(client: TestClient) -> None:
    schedules = client.get("/api/v1/rituals/schedules")
    assert schedules.status_code == 200
    names = [s["workflow_name"] for s in schedules.json()]
    assert names == ["morning_briefing", "evening_done_list", "adhd_tax_audit"]

    bad_cron = client.patch(
        "/api/v1/rituals/schedules/morning_briefing",
        json={"cron_expr": "bad cron"},
    )
    assert bad_cron.status_code == 400

    unknown_sched = client.patch(
        "/api/v1/rituals/schedules/does_not_exist",
        json={"enabled": False},
    )
    assert unknown_sched.status_code == 404

    patched = client.patch(
        "/api/v1/rituals/schedules/morning_briefing",
        json={"cron_expr": "30 7 * * 1-5", "enabled": True},
    )
    assert patched.status_code == 200
    assert patched.json()["cron_expr"] == "30 7 * * 1-5"

    sync_resp = client.post(
        "/api/v1/emails/sync",
        json={
            "messages": [
                {
                    "id": "api_sub_1",
                    "folder": "inbox",
                    "sender": "MusicApp <billing@musicapp.example>",
                    "subject": "Monthly subscription receipt",
                    "snippet": "Charged €9.99 monthly.",
                    "received_at": "2026-12-30T07:00:00Z",
                    "is_unread": True,
                }
            ]
        },
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["synced"] == 1

    emails_resp = client.get("/api/v1/emails", params={"folder": "inbox"})
    assert emails_resp.status_code == 200
    assert len(emails_resp.json()) == 1

    assert client.post("/api/v1/rituals/run/unknown").status_code == 404

    run_resp = client.post("/api/v1/rituals/run/morning_briefing", json={"date": "2026-12-30"})
    assert run_resp.status_code == 200
    run_id = run_resp.json()["id"]

    runs_resp = client.get("/api/v1/rituals/runs")
    assert runs_resp.status_code == 200
    assert any(r["id"] == run_id for r in runs_resp.json())

    retry_resp = client.post(f"/api/v1/rituals/runs/{run_id}/retry")
    assert retry_resp.status_code == 200
    assert retry_resp.json()["attempt_count"] == 2
    assert client.post("/api/v1/rituals/runs/missing_id/retry").status_code == 404

    latest_resp = client.get(
        "/api/v1/rituals/briefings/latest", params={"kind": "morning_briefing"}
    )
    assert latest_resp.status_code == 200
    assert latest_resp.json()["kind"] == "morning_briefing"

    briefings_resp = client.get("/api/v1/rituals/briefings")
    assert briefings_resp.status_code == 200
    assert len(briefings_resp.json()) >= 1

    assert client.post("/api/v1/rituals/run/adhd_tax_audit").status_code == 200
    tax = client.get("/api/v1/rituals/adhd-tax").json()
    assert tax["total_findings"] == 1
    finding_id = tax["findings"][0]["id"]

    q_next = client.post("/api/v1/rituals/adhd-tax/queue-next")
    assert q_next.status_code == 200
    assert q_next.json()["kind"] == "email_cancel"

    keep_resp = client.post(f"/api/v1/rituals/adhd-tax/{finding_id}/keep")
    assert keep_resp.status_code == 200
    assert keep_resp.json()["status"] == "kept"
    assert client.post("/api/v1/rituals/adhd-tax/missing/keep").status_code == 404

    notify_resp = client.post("/api/v1/rituals/test-notify")
    assert notify_resp.status_code == 200
    assert notify_resp.json()["sent"] is False


# ---------------------------------------------------------------------------
# FastMCP tools & focus://briefing/latest resource
# ---------------------------------------------------------------------------


async def test_mcp_ritual_tools_and_resource(test_settings: Settings) -> None:
    app = create_app(test_settings)
    mcp = app.state.mcp

    tool_names = {t.name for t in await mcp.list_tools()}
    expected_tools = {
        "run_ritual",
        "list_ritual_schedules",
        "update_ritual_schedule",
        "list_workflow_runs",
        "retry_workflow_run",
        "sync_email_messages",
        "get_adhd_tax_report",
        "queue_next_cancellation_draft",
    }
    assert expected_tools.issubset(tool_names)

    resource_uris = {str(r.uri) for r in await mcp.list_resources()}
    assert "focus://briefing/latest" in resource_uris

    # Empty briefing resource
    empty_res = await mcp.read_resource("focus://briefing/latest")
    empty_payload = json.loads(empty_res.contents[0].content)
    assert empty_payload == {"briefing": None}

    # list_ritual_schedules + update_ritual_schedule
    sched_res = await mcp.call_tool("list_ritual_schedules", {})
    scheds = json.loads(sched_res.content[0].text)
    assert len(scheds) == 3

    upd_res = await mcp.call_tool(
        "update_ritual_schedule",
        {"workflow_name": "evening_done_list", "cron_expr": "30 20 * * *", "enabled": True},
    )
    assert json.loads(upd_res.content[0].text)["cron_expr"] == "30 20 * * *"

    # sync_email_messages
    sync_res = await mcp.call_tool(
        "sync_email_messages",
        {
            "messages": [
                {
                    "id": "mcp_m1",
                    "folder": "inbox",
                    "sender": "VideoPro <billing@videopro.example>",
                    "subject": "Monthly renewal receipt",
                    "snippet": "Your monthly subscription renewed for $19.99.",
                    "received_at": "2026-12-30T07:00:00Z",
                    "is_unread": True,
                }
            ]
        },
    )
    assert json.loads(sync_res.content[0].text)["synced"] == 1

    # run_ritual morning_briefing -> populates focus://briefing/latest
    run_res = await mcp.call_tool(
        "run_ritual",
        {"workflow_name": "morning_briefing", "params": {"date": "2026-12-30"}},
    )
    run_data = json.loads(run_res.content[0].text)
    assert run_data["status"] == "completed"

    filled_res = await mcp.read_resource("focus://briefing/latest")
    filled_payload = json.loads(filled_res.contents[0].content)
    assert filled_payload["kind"] == "morning_briefing"

    # list_workflow_runs + retry_workflow_run
    runs_res = await mcp.call_tool("list_workflow_runs", {"limit": 10})
    assert len(json.loads(runs_res.content[0].text)) == 1

    retry_res = await mcp.call_tool("retry_workflow_run", {"run_id": run_data["id"]})
    assert json.loads(retry_res.content[0].text)["attempt_count"] == 2

    # adhd_tax_audit + get_adhd_tax_report + queue_next_cancellation_draft
    await mcp.call_tool("run_ritual", {"workflow_name": "adhd_tax_audit"})
    tax_res = await mcp.call_tool("get_adhd_tax_report", {})
    tax_data = json.loads(tax_res.content[0].text)
    assert tax_data["verified_monthly_total"] == pytest.approx(19.99)
    assert tax_data["currency"] == "USD"

    draft_res = await mcp.call_tool("queue_next_cancellation_draft", {})
    draft_data = json.loads(draft_res.content[0].text)
    assert draft_data["kind"] == "email_cancel"
    assert "VideoPro" in draft_data["title"]
