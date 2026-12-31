"""Agentic ritual services: schedules, email cache, briefings, Done List, and ADHD Tax Audit."""

from __future__ import annotations

import contextlib
import email
import imaplib
import json
import re
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.header import decode_header
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any, Literal

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    AdhdTaxReportOut,
    ApprovalCreate,
    ApprovalOut,
    BriefingOut,
    EmailFolder,
    EmailMessageIn,
    EmailMessageOut,
    EmailSyncRequest,
    RitualScheduleOut,
    RitualScheduleUpdate,
    SubscriptionCadence,
    SubscriptionConfidence,
    SubscriptionFindingOut,
    WorkflowRunOut,
)
from focus_os.services.approvals import create_approval, list_approvals
from focus_os.services.notifications import NotificationService
from focus_os.services.scheduler import compute_next_run, validate_cron_expr
from focus_os.services.tasks import (
    build_done_list,
    build_today_dashboard,
    today_utc_date,
    utc_now_iso,
)
from focus_os.services.vault import VaultService

RITUAL_NAMES: tuple[str, ...] = ("morning_briefing", "evening_done_list", "adhd_tax_audit")


@dataclass(frozen=True)
class _DefaultSchedule:
    workflow_name: str
    display_name: str
    cron_expr: str
    catchup_window_minutes: int
    description: str


DEFAULT_SCHEDULES: tuple[_DefaultSchedule, ...] = (
    _DefaultSchedule(
        workflow_name="morning_briefing",
        display_name="Morning Briefing",
        cron_expr="0 8 * * 1-5",
        catchup_window_minutes=180,
        description=(
            "Weekday 8 AM calm digest: Top 3, 2-min Quick Win, calendar, "
            "top 3 emails, and open promises."
        ),
    ),
    _DefaultSchedule(
        workflow_name="evening_done_list",
        display_name="Evening Did-Do List",
        cron_expr="0 20 * * *",
        catchup_window_minutes=180,
        description=(
            "Daily 8 PM win recap from completed tasks, focus sessions, "
            "calendar, and sent emails (zero to-dos)."
        ),
    ),
    _DefaultSchedule(
        workflow_name="adhd_tax_audit",
        display_name="ADHD Tax Subscription Audit",
        cron_expr="0 10 * * 0",
        catchup_window_minutes=360,
        description=(
            "Scans email receipts for recurring subscriptions & free trials, "
            "totals monthly bleed, and drafts cancellations one at a time."
        ),
    ),
)

_PROMISE_RE = re.compile(
    r"\b("
    r"i['’]?ll\s+send|"
    r"i\s+will\s+send|"
    r"will\s+send|"
    r"i['’]?ll\s+reply|"
    r"i\s+will\s+reply|"
    r"by\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|eod)|"
    r"get\s+back\s+to\s+you|"
    r"promised|"
    r"follow\s+up\s+by|"
    r"action\s+required|"
    r"deadline"
    r")\b",
    re.IGNORECASE,
)

_SUBSCRIPTION_KEYWORD_RE = re.compile(
    r"\b("
    r"subscription|renewal|renewing|auto[- ]?renew|recurring|monthly|"
    r"annual|yearly|free\s+trial|trial\s+ends|trial\s+ending|"
    r"billing|invoice|receipt|membership"
    r")\b",
    re.IGNORECASE,
)

_AMOUNT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"€\s*(\d{1,5}(?:[.,]\d{1,3})*)"), "EUR"),
    (re.compile(r"(\d{1,5}(?:[.,]\d{1,3})*)\s*(?:€|EUR\b)", re.IGNORECASE), "EUR"),
    (re.compile(r"\$\s*(\d{1,5}(?:[.,]\d{1,3})*)"), "USD"),
    (re.compile(r"(\d{1,5}(?:[.,]\d{1,3})*)\s*(?:\$|USD\b)", re.IGNORECASE), "USD"),
    (re.compile(r"£\s*(\d{1,5}(?:[.,]\d{1,3})*)"), "GBP"),
    (re.compile(r"(\d{1,5}(?:[.,]\d{1,3})*)\s*(?:£|GBP\b)", re.IGNORECASE), "GBP"),
)

_TRIAL_RE = re.compile(r"\b(free\s+trial|trial\s+ends|trial\s+ending|trial\s+period)\b", re.I)
_YEARLY_RE = re.compile(r"\b(annual|annually|yearly|per\s+year|12\s+months)\b|/yr\b|/year\b", re.I)
_MONTHLY_RE = re.compile(r"\b(monthly|per\s+month|every\s+month)\b|/mo\b|/month\b", re.I)

_GENERIC_SENDER_WORDS = re.compile(
    r"\b(billing|receipts?|invoices?|subscriptions?|support|team|notifications?|no[- ]?reply)\b",
    re.IGNORECASE,
)


class UnknownRitualError(LookupError):
    """Raised when a workflow_name is not one of the registered Focus OS rituals."""


class WorkflowRunNotFoundError(LookupError):
    """Raised when a workflow run ID does not exist."""


class SubscriptionFindingNotFoundError(LookupError):
    """Raised when a subscription finding ID does not exist."""


@dataclass
class _RitualOutcome:
    result: dict[str, Any] = field(default_factory=dict)
    degraded_notes: list[str] = field(default_factory=list)
    integration_errors: list[str] = field(default_factory=list)
    recovery_hints: list[str] = field(default_factory=list)


def _row_to_schedule(row: sqlite3.Row) -> RitualScheduleOut:
    return RitualScheduleOut(
        workflow_name=str(row["workflow_name"]),
        display_name=str(row["display_name"]),
        description=str(row["description"]),
        enabled=bool(row["enabled"]),
        cron_expr=str(row["cron_expr"]),
        catchup_window_minutes=int(row["catchup_window_minutes"]),
        last_slot_key=str(row["last_slot_key"]) if row["last_slot_key"] is not None else None,
        last_run_id=str(row["last_run_id"]) if row["last_run_id"] is not None else None,
        last_run_at=str(row["last_run_at"]) if row["last_run_at"] is not None else None,
        last_status=str(row["last_status"]) if row["last_status"] is not None else None,
        last_error=str(row["last_error"] or ""),
        next_run_at=str(row["next_run_at"]) if row["next_run_at"] is not None else None,
        updated_at=str(row["updated_at"]),
    )


def _row_to_workflow_run(row: sqlite3.Row) -> WorkflowRunOut:
    return WorkflowRunOut(
        id=str(row["id"]),
        workflow_name=str(row["workflow_name"]),
        trigger_source=str(row["trigger_source"]),
        status=str(row["status"]),
        params=json.loads(str(row["params_json"] or "{}")),
        result=json.loads(str(row["result_json"] or "{}")),
        error_detail=str(row["error_detail"] or ""),
        recovery_hint=str(row["recovery_hint"] or ""),
        attempt_count=int(row["attempt_count"] or 1),
        started_at=str(row["started_at"]),
        finished_at=str(row["finished_at"]) if row["finished_at"] is not None else None,
    )


def _row_to_briefing(row: sqlite3.Row) -> BriefingOut:
    return BriefingOut(
        id=str(row["id"]),
        kind=row["kind"],
        date=str(row["date"]),
        headline=str(row["headline"]),
        markdown=str(row["markdown"]),
        payload=json.loads(str(row["payload_json"] or "{}")),
        vault_path=str(row["vault_path"]) if row["vault_path"] is not None else None,
        degraded_notes=json.loads(str(row["degraded_notes_json"] or "[]")),
        created_at=str(row["created_at"]),
    )


def _row_to_email(row: sqlite3.Row) -> EmailMessageOut:
    return EmailMessageOut(
        id=str(row["id"]),
        folder=row["folder"],
        sender=str(row["sender"]),
        subject=str(row["subject"]),
        snippet=str(row["snippet"] or ""),
        received_at=str(row["received_at"]),
        is_unread=bool(row["is_unread"]),
        has_promise=bool(row["has_promise"]),
        promise_text=str(row["promise_text"] or ""),
        updated_at=str(row["updated_at"]),
    )


def _row_to_finding(row: sqlite3.Row) -> SubscriptionFindingOut:
    return SubscriptionFindingOut(
        id=str(row["id"]),
        vendor=str(row["vendor"]),
        amount=float(row["amount"]) if row["amount"] is not None else None,
        currency=str(row["currency"] or "EUR"),
        cadence=row["cadence"],
        monthly_estimate=(
            float(row["monthly_estimate"]) if row["monthly_estimate"] is not None else None
        ),
        confidence=row["confidence"],
        evidence_email_id=(
            str(row["evidence_email_id"]) if row["evidence_email_id"] is not None else None
        ),
        evidence_subject=str(row["evidence_subject"] or ""),
        status=row["status"],
        approval_id=str(row["approval_id"]) if row["approval_id"] is not None else None,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def ensure_default_schedules(db: Database, *, now: datetime | None = None) -> None:
    """Idempotently seed the 3 built-in ritual schedules without overwriting user edits."""
    ref = now.astimezone(UTC) if (now and now.tzinfo) else (now or datetime.now(UTC))
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=UTC)
    now_iso = ref.strftime("%Y-%m-%dT%H:%M:%SZ")

    with db.connect() as conn:
        for spec in DEFAULT_SCHEDULES:
            next_iso = compute_next_run(spec.cron_expr, ref).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn.execute(
                """
                INSERT OR IGNORE INTO ritual_schedules (
                    workflow_name, display_name, description, enabled, cron_expr,
                    catchup_window_minutes, last_slot_key, last_run_id, last_run_at,
                    last_status, last_error, next_run_at, updated_at
                ) VALUES (?, ?, ?, 1, ?, ?, NULL, NULL, NULL, NULL, '', ?, ?)
                """,
                (
                    spec.workflow_name,
                    spec.display_name,
                    spec.description,
                    spec.cron_expr,
                    spec.catchup_window_minutes,
                    next_iso,
                    now_iso,
                ),
            )


def list_ritual_schedules(db: Database) -> list[RitualScheduleOut]:
    """Ensure defaults exist and return all ritual schedules."""
    ensure_default_schedules(db)
    order_case = (
        "CASE workflow_name "
        "WHEN 'morning_briefing' THEN 0 "
        "WHEN 'evening_done_list' THEN 1 "
        "WHEN 'adhd_tax_audit' THEN 2 "
        "ELSE 3 END"
    )
    with db.connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM ritual_schedules ORDER BY {order_case}, workflow_name ASC"
        ).fetchall()
    return [_row_to_schedule(row) for row in rows]


def update_ritual_schedule(
    db: Database,
    workflow_name: str,
    update: RitualScheduleUpdate,
) -> RitualScheduleOut:
    """Update a ritual schedule, validating cron syntax and recomputing next_run_at."""
    ensure_default_schedules(db)
    now_dt = datetime.now(UTC)
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM ritual_schedules WHERE workflow_name = ?",
            (workflow_name,),
        ).fetchone()
        if row is None:
            raise UnknownRitualError(f"Unknown ritual workflow: '{workflow_name}'")

        enabled = int(update.enabled) if update.enabled is not None else int(row["enabled"])
        cron_expr = update.cron_expr.strip() if update.cron_expr is not None else str(
            row["cron_expr"]
        )
        validate_cron_expr(cron_expr)
        catchup = (
            update.catchup_window_minutes
            if update.catchup_window_minutes is not None
            else int(row["catchup_window_minutes"])
        )
        next_run_iso = compute_next_run(cron_expr, now_dt).strftime("%Y-%m-%dT%H:%M:%SZ")

        conn.execute(
            """
            UPDATE ritual_schedules
            SET enabled = ?,
                cron_expr = ?,
                catchup_window_minutes = ?,
                next_run_at = ?,
                updated_at = ?
            WHERE workflow_name = ?
            """,
            (enabled, cron_expr, catchup, next_run_iso, now_iso, workflow_name),
        )
        updated = conn.execute(
            "SELECT * FROM ritual_schedules WHERE workflow_name = ?",
            (workflow_name,),
        ).fetchone()
    return _row_to_schedule(updated)


def _detect_promise(subject: str, snippet: str) -> tuple[bool, str]:
    text = f"{subject}. {snippet}".strip()
    match = _PROMISE_RE.search(text)
    if not match:
        return False, ""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    for sentence in sentences:
        if _PROMISE_RE.search(sentence):
            cleaned = re.sub(r"\s+", " ", sentence).strip()
            return True, cleaned[:200]
    fallback = re.sub(r"\s+", " ", text[max(0, match.start() - 30) : match.end() + 70]).strip()
    return True, fallback[:200]


def sync_emails(db: Database, request: EmailSyncRequest) -> list[EmailMessageOut]:
    """Upsert inbox/sent email metadata into email_cache with automatic promise detection."""
    now = utc_now_iso()
    synced_ids: list[str] = []

    with db.connect() as conn:
        if request.replace_folder is not None:
            conn.execute("DELETE FROM email_cache WHERE folder = ?", (request.replace_folder,))

        for msg in request.messages:
            msg_id = (msg.id or "").strip() or f"mail_{uuid.uuid4().hex[:12]}"
            has_promise, promise_text = _detect_promise(msg.subject, msg.snippet)
            conn.execute(
                """
                INSERT INTO email_cache (
                    id, folder, sender, subject, snippet, received_at,
                    is_unread, has_promise, promise_text, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    folder = excluded.folder,
                    sender = excluded.sender,
                    subject = excluded.subject,
                    snippet = excluded.snippet,
                    received_at = excluded.received_at,
                    is_unread = excluded.is_unread,
                    has_promise = excluded.has_promise,
                    promise_text = excluded.promise_text,
                    updated_at = excluded.updated_at
                """,
                (
                    msg_id,
                    msg.folder,
                    msg.sender.strip(),
                    msg.subject.strip(),
                    msg.snippet.strip(),
                    msg.received_at.strip(),
                    int(msg.is_unread),
                    int(has_promise),
                    promise_text,
                    now,
                ),
            )
            synced_ids.append(msg_id)

        if not synced_ids:
            return []
        placeholders = ",".join("?" for _ in synced_ids)
        rows = conn.execute(
            f"SELECT * FROM email_cache WHERE id IN ({placeholders}) ORDER BY received_at DESC",
            synced_ids,
        ).fetchall()

    return [_row_to_email(row) for row in rows]


def list_emails(
    db: Database,
    *,
    folder: EmailFolder | None = None,
    limit: int = 20,
) -> list[EmailMessageOut]:
    """List cached emails ordered newest first."""
    capped = max(1, min(limit, 200))
    with db.connect() as conn:
        if folder is not None:
            rows = conn.execute(
                "SELECT * FROM email_cache WHERE folder = ? "
                "ORDER BY received_at DESC, rowid DESC LIMIT ?",
                (folder, capped),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM email_cache ORDER BY received_at DESC, rowid DESC LIMIT ?",
                (capped,),
            ).fetchall()
    return [_row_to_email(row) for row in rows]


def _decode_mime_header(raw_value: str | None) -> str:
    if not raw_value:
        return ""
    parts: list[str] = []
    for chunk, encoding in decode_header(raw_value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(encoding or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def _extract_snippet(message: Message) -> str:
    text = ""
    if message.is_multipart():
        for part in message.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition") or "")
            if content_type == "text/plain" and "attachment" not in disposition.lower():
                payload = part.get_payload(decode=True)
                if isinstance(payload, bytes):
                    charset = part.get_content_charset() or "utf-8"
                    text = payload.decode(charset, errors="replace")
                    break
    else:
        payload = message.get_payload(decode=True)
        if isinstance(payload, bytes):
            charset = message.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
    return re.sub(r"\s+", " ", text).strip()[:280]


def pull_imap_emails(
    db: Database,
    settings: Settings,
    *,
    limit: int = 20,
    timeout_seconds: float = 5.0,
) -> tuple[int, str | None]:
    """Optionally pull recent INBOX headers via stdlib IMAP4_SSL; degrades gracefully."""
    host = (settings.imap_host or "").strip()
    user = (settings.imap_user or "").strip()
    password = settings.imap_password or ""
    if not host or not user or not password:
        return 0, None

    client: imaplib.IMAP4_SSL | None = None
    try:
        client = imaplib.IMAP4_SSL(host, settings.imap_port, timeout=timeout_seconds)
        client.login(user, password)
        client.select("INBOX", readonly=True)
        status, data = client.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return 0, None
        uids = data[0].split()[-max(1, min(limit, 50)) :]
        messages: list[EmailMessageIn] = []
        for uid in reversed(uids):
            fetch_status, fetched = client.fetch(uid, "(FLAGS BODY.PEEK[])")
            if fetch_status != "OK" or not fetched:
                continue
            raw_bytes = b""
            flags_str = ""
            for item in fetched:
                if isinstance(item, tuple) and len(item) >= 2:
                    flags_str = item[0].decode("utf-8", errors="ignore")
                    raw_bytes = item[1]
                    break
            if not raw_bytes:
                continue
            parsed = email.message_from_bytes(raw_bytes)
            msg_id = (parsed.get("Message-ID") or f"imap_{uid.decode('ascii', 'ignore')}").strip()
            sender = _decode_mime_header(parsed.get("From")) or "unknown@example.com"
            subject = _decode_mime_header(parsed.get("Subject")) or "(no subject)"
            date_hdr = parsed.get("Date")
            if date_hdr:
                try:
                    received_dt = parsedate_to_datetime(date_hdr).astimezone(UTC)
                except (TypeError, ValueError):
                    received_dt = datetime.now(UTC)
            else:
                received_dt = datetime.now(UTC)
            is_unread = "\\Seen" not in flags_str
            messages.append(
                EmailMessageIn(
                    id=msg_id[:200],
                    folder="inbox",
                    sender=sender[:240],
                    subject=subject[:320],
                    snippet=_extract_snippet(parsed),
                    received_at=received_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    is_unread=is_unread,
                )
            )
        synced = sync_emails(db, EmailSyncRequest(messages=messages))
        return len(synced), None
    except Exception as exc:
        return 0, f"IMAP sync failed: {exc}"
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.logout()


def list_briefings(db: Database, limit: int = 10) -> list[BriefingOut]:
    """List saved morning/evening briefings newest first."""
    capped = max(1, min(limit, 100))
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM briefings ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (capped,),
        ).fetchall()
    return [_row_to_briefing(row) for row in rows]


def get_latest_briefing(
    db: Database,
    kind: Literal["morning_briefing", "evening_done_list"] | None = None,
) -> BriefingOut | None:
    """Return the most recent briefing (filtered by kind if provided)."""
    with db.connect() as conn:
        if kind is not None:
            row = conn.execute(
                "SELECT * FROM briefings WHERE kind = ? ORDER BY created_at DESC, rowid DESC "
                "LIMIT 1",
                (kind,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM briefings ORDER BY created_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
    return _row_to_briefing(row) if row is not None else None


def _save_briefing(
    db: Database,
    *,
    kind: Literal["morning_briefing", "evening_done_list"],
    date_str: str,
    headline: str,
    markdown: str,
    payload: dict[str, Any],
    vault_path: str | None,
    degraded_notes: list[str],
) -> BriefingOut:
    now = utc_now_iso()
    briefing_id = f"brf_{uuid.uuid4().hex[:12]}"
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO briefings (
                id, kind, date, headline, markdown, payload_json,
                vault_path, degraded_notes_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                briefing_id,
                kind,
                date_str,
                headline,
                markdown,
                json.dumps(payload),
                vault_path,
                json.dumps(degraded_notes),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM briefings WHERE id = ?", (briefing_id,)).fetchone()
    return _row_to_briefing(row)


def _exec_morning_briefing(
    db: Database,
    settings: Settings,
    date_str: str | None = None,
) -> _RitualOutcome:
    target_date = date_str or today_utc_date()
    degraded_notes: list[str] = []
    integration_errors: list[str] = []
    recovery_hints: list[str] = []

    _, imap_error = pull_imap_emails(db, settings)
    if imap_error:
        degraded_notes.append(imap_error)
        integration_errors.append(imap_error)
        recovery_hints.append(
            "Verify FOCUS_IMAP_HOST / credentials or push emails via MCP sync_email_messages."
        )

    dashboard = build_today_dashboard(db, target_date)

    with db.connect() as conn:
        total_emails = int(conn.execute("SELECT COUNT(*) FROM email_cache").fetchone()[0])
        top_email_rows = conn.execute(
            """
            SELECT * FROM email_cache
            WHERE folder = 'inbox'
            ORDER BY is_unread DESC, received_at DESC, rowid DESC
            LIMIT 3
            """
        ).fetchall()
        promise_rows = conn.execute(
            """
            SELECT * FROM email_cache
            WHERE has_promise = 1
            ORDER BY received_at DESC, rowid DESC
            LIMIT 5
            """
        ).fetchall()

    top_emails = [_row_to_email(r) for r in top_email_rows]
    open_promises = [_row_to_email(r) for r in promise_rows]

    if total_emails == 0:
        degraded_notes.append(
            "No emails synced yet — push via MCP sync_email_messages or configure IMAP."
        )

    top3_count = len(dashboard.top3)
    qw_label = dashboard.quick_win.title if dashboard.quick_win else "Pick one tiny 2-min starter"
    headline = f"Morning Briefing ({target_date}): {top3_count} Top-3 · Quick Win: {qw_label}"

    lines: list[str] = [f"**{headline}**", ""]
    lines.append("### Easiest 2-Min Quick Win")
    if dashboard.quick_win is not None:
        step = dashboard.quick_win.first_step or dashboard.quick_win.title
        lines.append(
            f"- **{dashboard.quick_win.title}** "
            f"({dashboard.quick_win.realistic_minutes} min realistic) — First step: {step}"
        )
    else:
        lines.append("- Clear deck right now — capture one tiny starter when ready.")
    lines.append("")

    lines.append("### Top 3")
    if dashboard.top3:
        for task in dashboard.top3[:3]:
            lines.append(f"- {task.title} ({task.realistic_minutes} min realistic)")
    else:
        lines.append("- No Top-3 tasks pinned yet.")
    lines.append("")

    lines.append("### Calendar")
    if dashboard.calendar:
        for event in dashboard.calendar[:5]:
            slot = "All day" if event.all_day else event.start_at[11:16]
            loc = f" · {event.location}" if event.location else ""
            lines.append(f"- {slot} — {event.title}{loc}")
    else:
        lines.append("- No calendar blocks today.")
    lines.append("")

    lines.append("### Top 3 Emails")
    if top_emails:
        for mail in top_emails[:3]:
            marker = "[Unread] " if mail.is_unread else ""
            lines.append(f"- {marker}{mail.subject} — _{mail.sender}_")
    else:
        lines.append("- Inbox clear (or not synced yet).")

    if open_promises:
        lines.append("")
        lines.append("### Open Promises")
        for mail in open_promises[:5]:
            lines.append(f"- {mail.promise_text or mail.subject} — _{mail.sender}_")

    if degraded_notes:
        lines.append("")
        lines.append("### Notes")
        for note in degraded_notes[:5]:
            lines.append(f"- {note}")

    markdown = "\n".join(lines).strip()
    rel_path = f"Daily/{target_date}.md"
    written_vault_path: str | None = None
    try:
        VaultService(db, settings).append_note(rel_path, markdown, heading="Morning Briefing")
        written_vault_path = rel_path
    except Exception as exc:
        err = f"Vault write failed: {exc}"
        degraded_notes.append(err)
        integration_errors.append(err)
        recovery_hints.append("Check FOCUS_VAULT_PATH permissions and disk space, then retry.")

    notify_body = (
        f"Quick Win: {qw_label}\n"
        f"Top 3: {top3_count} · Calendar: {len(dashboard.calendar)} · Emails: {len(top_emails)}"
    )
    notify_res = NotificationService(settings).send(headline, notify_body, priority="default")
    if notify_res.errors:
        for n_err in notify_res.errors:
            degraded_notes.append(f"Notification failed ({n_err})")
            integration_errors.append(f"Notification failed ({n_err})")
        recovery_hints.append("Verify FOCUS_NTFY_URL or Telegram bot credentials.")

    payload: dict[str, Any] = {
        "date": target_date,
        "top3_count": top3_count,
        "quick_win_title": dashboard.quick_win.title if dashboard.quick_win else None,
        "calendar_count": len(dashboard.calendar),
        "email_count": len(top_emails),
        "open_promise_count": len(open_promises),
        "notify": notify_res.model_dump(),
    }
    briefing = _save_briefing(
        db,
        kind="morning_briefing",
        date_str=target_date,
        headline=headline,
        markdown=markdown,
        payload=payload,
        vault_path=written_vault_path,
        degraded_notes=degraded_notes,
    )
    return _RitualOutcome(
        result={
            "briefing_id": briefing.id,
            "kind": briefing.kind,
            "date": target_date,
            "headline": headline,
            "vault_path": written_vault_path,
            "degraded_notes": degraded_notes,
            "notify": notify_res.model_dump(),
        },
        degraded_notes=degraded_notes,
        integration_errors=integration_errors,
        recovery_hints=recovery_hints,
    )


def _exec_evening_done_list(
    db: Database,
    settings: Settings,
    date_str: str | None = None,
) -> _RitualOutcome:
    target_date = date_str or today_utc_date()
    degraded_notes: list[str] = []
    integration_errors: list[str] = []
    recovery_hints: list[str] = []

    done = build_done_list(db, target_date)

    with db.connect() as conn:
        sent_rows = conn.execute(
            """
            SELECT * FROM email_cache
            WHERE folder = 'sent' AND substr(received_at, 1, 10) = ?
            ORDER BY received_at DESC, rowid DESC
            LIMIT 10
            """,
            (target_date,),
        ).fetchall()
    sent_emails = [_row_to_email(r) for r in sent_rows]

    task_items = [item for item in done.items if item.kind == "task"]
    session_items = [item for item in done.items if item.kind == "focus_session"]
    cal_items = [item for item in done.items if item.kind == "calendar"]
    total_wins = len(done.items) + len(sent_emails)

    if total_wins == 0:
        headline = f"Evening Recap ({target_date}): Quiet day — rest counts too"
    else:
        headline = f"Evening Recap ({target_date}): {total_wins} real wins logged"

    lines: list[str] = [f"**{headline}**", ""]
    if total_wins == 0:
        lines.append("- Zero pressure tonight. Showing up and checking in already counts.")
    else:
        if task_items:
            lines.append("### Finished Tasks")
            for item in task_items[:5]:
                detail = f" ({item.detail})" if item.detail else ""
                lines.append(f"- {item.title}{detail}")
            lines.append("")
        if session_items:
            lines.append("### Focus Sessions Completed")
            for item in session_items[:5]:
                detail = f" — {item.detail}" if item.detail else ""
                lines.append(f"- {item.title}{detail}")
            lines.append("")
        if cal_items:
            lines.append("### Calendar Moments Kept")
            for item in cal_items[:5]:
                lines.append(f"- {item.title}")
            lines.append("")
        if sent_emails:
            lines.append("### Emails Sent")
            for mail in sent_emails[:5]:
                lines.append(f"- {mail.subject}")

    markdown = "\n".join(lines).strip()
    rel_path = f"Daily/{target_date}.md"
    written_vault_path: str | None = None
    try:
        VaultService(db, settings).append_note(rel_path, markdown, heading="Done Today")
        written_vault_path = rel_path
    except Exception as exc:
        err = f"Vault write failed: {exc}"
        degraded_notes.append(err)
        integration_errors.append(err)
        recovery_hints.append("Check FOCUS_VAULT_PATH permissions and disk space, then retry.")

    notify_body = (
        f"Wins today: {total_wins} "
        f"(tasks: {len(task_items)}, focus: {len(session_items)}, sent emails: {len(sent_emails)})."
    )
    notify_res = NotificationService(settings).send(headline, notify_body, priority="low")
    if notify_res.errors:
        for n_err in notify_res.errors:
            degraded_notes.append(f"Notification failed ({n_err})")
            integration_errors.append(f"Notification failed ({n_err})")
        recovery_hints.append("Verify FOCUS_NTFY_URL or Telegram bot credentials.")

    payload: dict[str, Any] = {
        "date": target_date,
        "total_wins": total_wins,
        "tasks_done": len(task_items),
        "focus_sessions_done": len(session_items),
        "calendar_kept": len(cal_items),
        "sent_emails": [
            {"id": m.id, "subject": m.subject, "received_at": m.received_at}
            for m in sent_emails
        ],
        "notify": notify_res.model_dump(),
    }
    briefing = _save_briefing(
        db,
        kind="evening_done_list",
        date_str=target_date,
        headline=headline,
        markdown=markdown,
        payload=payload,
        vault_path=written_vault_path,
        degraded_notes=degraded_notes,
    )
    return _RitualOutcome(
        result={
            "briefing_id": briefing.id,
            "kind": briefing.kind,
            "date": target_date,
            "headline": headline,
            "total_wins": total_wins,
            "vault_path": written_vault_path,
            "degraded_notes": degraded_notes,
            "notify": notify_res.model_dump(),
        },
        degraded_notes=degraded_notes,
        integration_errors=integration_errors,
        recovery_hints=recovery_hints,
    )


def _parse_amount(raw: str) -> float | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        if re.search(r",\d{1,2}$", cleaned):
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return round(value, 2) if value > 0 else None


def _extract_amount_and_currency(text: str) -> tuple[float | None, str]:
    for pattern, currency in _AMOUNT_PATTERNS:
        match = pattern.search(text)
        if match:
            amount = _parse_amount(match.group(1))
            if amount is not None:
                return amount, currency
    return None, "EUR"


def _extract_cadence(text: str) -> SubscriptionCadence:
    if _TRIAL_RE.search(text):
        return "trial"
    if _YEARLY_RE.search(text):
        return "yearly"
    if _MONTHLY_RE.search(text):
        return "monthly"
    return "unknown"


def _extract_vendor(sender: str, subject: str) -> str:
    display_name, addr = parseaddr(sender)
    if display_name.strip():
        cleaned = _GENERIC_SENDER_WORDS.sub("", display_name).strip(" -|:,.")
        if cleaned:
            return cleaned[:80]
        return display_name.strip()[:80]
    if "@" in addr:
        domain = addr.split("@", 1)[1].split(".", 1)[0]
        if domain and domain.lower() not in {"gmail", "outlook", "yahoo", "mail", "noreply"}:
            return domain.replace("-", " ").replace("_", " ").title()[:80]
    prefix = re.split(r"\s*[-:|—]\s*", subject.strip())[0]
    return (prefix or "Unknown Vendor")[:80]


def _extract_reply_email(sender: str) -> str:
    _, addr = parseaddr(sender)
    return addr.strip() if "@" in addr else sender.strip()


def get_adhd_tax_report(db: Database) -> AdhdTaxReportOut:
    """Summarize detected recurring subscriptions with verified monthly sum and uncertainty."""
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM subscription_findings
            ORDER BY COALESCE(monthly_estimate, -1) DESC, vendor ASC
            """
        ).fetchall()
    findings = [_row_to_finding(r) for r in rows]
    active = [f for f in findings if f.status in ("detected", "queued_cancel")]
    verified_active = [
        f for f in active if f.confidence == "verified" and f.monthly_estimate is not None
    ]
    verified_total = round(sum(f.monthly_estimate or 0.0 for f in verified_active), 2)
    uncertain_count = sum(1 for f in active if f.confidence == "uncertain")
    pending_cancel_count = sum(1 for f in findings if f.status == "queued_cancel")
    currency = verified_active[0].currency if verified_active else "EUR"

    return AdhdTaxReportOut(
        total_findings=len(findings),
        verified_monthly_total=verified_total,
        currency=currency,
        uncertain_count=uncertain_count,
        pending_cancel_count=pending_cancel_count,
        findings=findings,
    )


def queue_next_cancellation_draft(db: Database) -> ApprovalOut | None:
    """Queue at most ONE pending A4 cancellation draft (highest monthly bleed first)."""
    pending_cancels = list_approvals(db, status="pending", kind="email_cancel")
    if pending_cancels:
        return pending_cancels[0]

    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM subscription_findings
            WHERE status = 'detected'
            ORDER BY COALESCE(monthly_estimate, -1) DESC, created_at ASC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None

        finding = _row_to_finding(row)
        slug = re.sub(r"[^a-z0-9]+", "", finding.vendor.lower()) or "vendor"
        to_email = f"billing@{slug}.example"
        if finding.evidence_email_id:
            email_row = conn.execute(
                "SELECT sender FROM email_cache WHERE id = ?",
                (finding.evidence_email_id,),
            ).fetchone()
            if email_row is not None:
                to_email = _extract_reply_email(str(email_row["sender"]))

    estimate_label = (
        f"{finding.monthly_estimate:.2f} {finding.currency}/mo"
        if finding.monthly_estimate is not None
        else "amount unverified"
    )
    body = (
        f"Hello {finding.vendor} team,\n\n"
        f"Please cancel my subscription (reference: {finding.evidence_subject or finding.vendor}) "
        "effective at the end of the current billing period, and confirm there will be no further "
        "automatic renewals.\n\n"
        "Thank you!"
    )
    approval = create_approval(
        db,
        ApprovalCreate(
            kind="email_cancel",
            title=f"Cancel subscription: {finding.vendor}",
            summary=f"One-at-a-time draft ({estimate_label}). Requires A4 approval before sending.",
            payload={
                "vendor": finding.vendor,
                "to_email": to_email,
                "subject": f"Cancellation request — {finding.vendor}",
                "body": body,
                "monthly_estimate": finding.monthly_estimate,
                "currency": finding.currency,
                "finding_id": finding.id,
            },
        ),
    )

    now = utc_now_iso()
    with db.connect() as conn:
        conn.execute(
            """
            UPDATE subscription_findings
            SET status = 'queued_cancel', approval_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (approval.id, now, finding.id),
        )
    return approval


def mark_finding_kept(db: Database, finding_id: str) -> SubscriptionFindingOut:
    """Mark a subscription finding as intentionally kept so future audits never re-flag it."""
    now = utc_now_iso()
    with db.connect() as conn:
        existing = conn.execute(
            "SELECT id FROM subscription_findings WHERE id = ?",
            (finding_id,),
        ).fetchone()
        if existing is None:
            raise SubscriptionFindingNotFoundError(f"Subscription finding '{finding_id}' not found")
        conn.execute(
            """
            UPDATE subscription_findings
            SET status = 'kept', updated_at = ?
            WHERE id = ?
            """,
            (now, finding_id),
        )
        updated = conn.execute(
            "SELECT * FROM subscription_findings WHERE id = ?",
            (finding_id,),
        ).fetchone()
    return _row_to_finding(updated)


def _exec_adhd_tax_audit(db: Database, settings: Settings) -> _RitualOutcome:
    degraded_notes: list[str] = []
    integration_errors: list[str] = []
    recovery_hints: list[str] = []
    now = utc_now_iso()

    _, imap_error = pull_imap_emails(db, settings)
    if imap_error:
        degraded_notes.append(imap_error)
        integration_errors.append(imap_error)
        recovery_hints.append(
            "Verify FOCUS_IMAP_HOST / credentials or push receipts via MCP sync_email_messages."
        )

    with db.connect() as conn:
        email_rows = conn.execute(
            "SELECT * FROM email_cache WHERE folder = 'inbox' ORDER BY received_at DESC"
        ).fetchall()
        existing_rows = conn.execute("SELECT * FROM subscription_findings").fetchall()

    existing_by_vendor: dict[str, sqlite3.Row] = {
        str(r["vendor"]).lower(): r for r in existing_rows
    }

    scanned = len(email_rows)
    if scanned == 0:
        degraded_notes.append(
            "No inbox emails synced yet — push receipts via MCP sync_email_messages "
            "or configure IMAP."
        )

    new_or_updated = 0
    with db.connect() as conn:
        for row in email_rows:
            subject = str(row["subject"])
            snippet = str(row["snippet"] or "")
            sender = str(row["sender"])
            combined = f"{subject} {snippet}"
            if not _SUBSCRIPTION_KEYWORD_RE.search(combined):
                continue

            vendor = _extract_vendor(sender, subject)
            vendor_key = vendor.lower()
            existing = existing_by_vendor.get(vendor_key)
            if existing is not None and str(existing["status"]) in ("kept", "cancelled"):
                continue

            amount, currency = _extract_amount_and_currency(combined)
            cadence = _extract_cadence(combined)

            monthly_estimate: float | None
            if amount is not None and cadence == "monthly":
                monthly_estimate = round(amount, 2)
            elif amount is not None and cadence == "yearly":
                monthly_estimate = round(amount / 12.0, 2)
            elif amount is not None and cadence == "trial":
                monthly_estimate = round(amount, 2)
            else:
                monthly_estimate = None

            confidence: SubscriptionConfidence = (
                "verified" if (amount is not None and cadence in ("monthly", "yearly"))
                else "uncertain"
            )

            if existing is None:
                finding_id = f"sub_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO subscription_findings (
                        id, vendor, amount, currency, cadence, monthly_estimate,
                        confidence, evidence_email_id, evidence_subject, status,
                        approval_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'detected', NULL, ?, ?)
                    """,
                    (
                        finding_id,
                        vendor,
                        amount,
                        currency,
                        cadence,
                        monthly_estimate,
                        confidence,
                        str(row["id"]),
                        subject,
                        now,
                        now,
                    ),
                )
                created_row = conn.execute(
                    "SELECT * FROM subscription_findings WHERE id = ?",
                    (finding_id,),
                ).fetchone()
                existing_by_vendor[vendor_key] = created_row
                new_or_updated += 1
            else:
                # Only enrich fields without resetting queued_cancel or kept status.
                if (
                    existing["monthly_estimate"] is None and monthly_estimate is not None
                ) or (
                    existing["confidence"] == "uncertain" and confidence == "verified"
                ):
                    conn.execute(
                        """
                        UPDATE subscription_findings
                        SET amount = ?, currency = ?, cadence = ?, monthly_estimate = ?,
                            confidence = ?, evidence_email_id = ?, evidence_subject = ?,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            amount,
                            currency,
                            cadence,
                            monthly_estimate,
                            confidence,
                            str(row["id"]),
                            subject,
                            now,
                            str(existing["id"]),
                        ),
                    )
                    new_or_updated += 1

    queued = queue_next_cancellation_draft(db)
    report = get_adhd_tax_report(db)

    if report.total_findings > 0:
        title = (
            f"ADHD Tax Audit: {report.verified_monthly_total:.2f} {report.currency}/mo verified"
        )
        body = (
            f"Findings: {report.total_findings} ({report.uncertain_count} uncertain). "
            + (f"Draft ready: {queued.title}." if queued else "No cancellation draft pending.")
        )
        notify_res = NotificationService(settings).send(title, body, priority="default")
        if notify_res.errors:
            for n_err in notify_res.errors:
                degraded_notes.append(f"Notification failed ({n_err})")
                integration_errors.append(f"Notification failed ({n_err})")
            recovery_hints.append("Verify FOCUS_NTFY_URL or Telegram bot credentials.")
        notify_dump = notify_res.model_dump()
    else:
        notify_dump = {"sent": False, "channels": [], "errors": []}

    return _RitualOutcome(
        result={
            "emails_scanned": scanned,
            "new_or_updated": new_or_updated,
            "report": report.model_dump(),
            "queued_approval_id": queued.id if queued else None,
            "degraded_notes": degraded_notes,
            "notify": notify_dump,
        },
        degraded_notes=degraded_notes,
        integration_errors=integration_errors,
        recovery_hints=recovery_hints,
    )


def execute_ritual(
    db: Database,
    settings: Settings,
    workflow_name: str,
    *,
    trigger_source: str = "manual",
    params: dict[str, Any] | None = None,
    attempt: int = 1,
) -> WorkflowRunOut:
    """Unified ritual executor with error capture, recovery hints, and schedule bookkeeping."""
    if workflow_name not in RITUAL_NAMES:
        raise UnknownRitualError(f"Unknown ritual workflow: '{workflow_name}'")

    ensure_default_schedules(db)
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    safe_params = dict(params or {})
    started_at = utc_now_iso()

    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO workflow_runs (
                id, workflow_name, trigger_source, status, params_json,
                result_json, error_detail, recovery_hint, attempt_count,
                started_at, finished_at
            ) VALUES (?, ?, ?, 'running', ?, '{}', '', '', ?, ?, NULL)
            """,
            (run_id, workflow_name, trigger_source, json.dumps(safe_params), attempt, started_at),
        )

    status = "completed"
    result_data: dict[str, Any] = {}
    error_detail = ""
    recovery_hint = ""

    try:
        date_param = safe_params.get("date")
        date_str = str(date_param) if isinstance(date_param, str) and date_param.strip() else None
        if workflow_name == "morning_briefing":
            outcome = _exec_morning_briefing(db, settings, date_str=date_str)
        elif workflow_name == "evening_done_list":
            outcome = _exec_evening_done_list(db, settings, date_str=date_str)
        else:
            outcome = _exec_adhd_tax_audit(db, settings)

        result_data = outcome.result
        if outcome.integration_errors:
            status = "degraded"
            error_detail = "; ".join(outcome.integration_errors)
            recovery_hint = " ".join(dict.fromkeys(outcome.recovery_hints))
    except Exception as exc:
        status = "failed"
        error_detail = str(exc) or exc.__class__.__name__
        recovery_hint = (
            f"Retry '{workflow_name}' after checking Vault path, SQLite DB, and optional "
            "integration credentials."
        )

    finished_dt = datetime.now(UTC)
    finished_at = finished_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    with db.connect() as conn:
        conn.execute(
            """
            UPDATE workflow_runs
            SET status = ?,
                result_json = ?,
                error_detail = ?,
                recovery_hint = ?,
                finished_at = ?
            WHERE id = ?
            """,
            (status, json.dumps(result_data), error_detail, recovery_hint, finished_at, run_id),
        )

        sched_row = conn.execute(
            "SELECT cron_expr FROM ritual_schedules WHERE workflow_name = ?",
            (workflow_name,),
        ).fetchone()
        next_run_iso: str | None = None
        if sched_row is not None:
            with contextlib.suppress(ValueError):
                next_run_iso = compute_next_run(str(sched_row["cron_expr"]), finished_dt).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                )
            conn.execute(
                """
                UPDATE ritual_schedules
                SET last_run_id = ?,
                    last_run_at = ?,
                    last_status = ?,
                    last_error = ?,
                    next_run_at = COALESCE(?, next_run_at),
                    updated_at = ?
                WHERE workflow_name = ?
                """,
                (
                    run_id,
                    finished_at,
                    status,
                    error_detail,
                    next_run_iso,
                    finished_at,
                    workflow_name,
                ),
            )

        run_row = conn.execute("SELECT * FROM workflow_runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_workflow_run(run_row)


def run_morning_briefing(
    db: Database,
    settings: Settings,
    *,
    date_str: str | None = None,
    trigger_source: str = "manual",
) -> WorkflowRunOut:
    """Execute the Morning Briefing ritual via the unified runner."""
    params = {"date": date_str} if date_str else None
    return execute_ritual(
        db,
        settings,
        "morning_briefing",
        trigger_source=trigger_source,
        params=params,
    )


def run_evening_done_list(
    db: Database,
    settings: Settings,
    *,
    date_str: str | None = None,
    trigger_source: str = "manual",
) -> WorkflowRunOut:
    """Execute the Evening Did-Do List ritual via the unified runner."""
    params = {"date": date_str} if date_str else None
    return execute_ritual(
        db,
        settings,
        "evening_done_list",
        trigger_source=trigger_source,
        params=params,
    )


def run_adhd_tax_audit(
    db: Database,
    settings: Settings,
    *,
    trigger_source: str = "manual",
) -> WorkflowRunOut:
    """Execute the ADHD Tax Subscription Audit ritual via the unified runner."""
    return execute_ritual(db, settings, "adhd_tax_audit", trigger_source=trigger_source)


def list_workflow_runs(
    db: Database,
    *,
    limit: int = 20,
    status: str | None = None,
) -> list[WorkflowRunOut]:
    """List ritual workflow execution logs newest first."""
    capped = max(1, min(limit, 200))
    with db.connect() as conn:
        if status is not None:
            rows = conn.execute(
                "SELECT * FROM workflow_runs WHERE status = ? "
                "ORDER BY started_at DESC, rowid DESC LIMIT ?",
                (status, capped),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM workflow_runs ORDER BY started_at DESC, rowid DESC LIMIT ?",
                (capped,),
            ).fetchall()
    return [_row_to_workflow_run(row) for row in rows]


def retry_workflow_run(
    db: Database,
    settings: Settings,
    run_id: str,
) -> WorkflowRunOut:
    """Re-execute a previous workflow run with an incremented attempt count."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM workflow_runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise WorkflowRunNotFoundError(f"Workflow run '{run_id}' not found")
    prior = _row_to_workflow_run(row)
    return execute_ritual(
        db,
        settings,
        prior.workflow_name,
        trigger_source="retry",
        params=prior.params,
        attempt=prior.attempt_count + 1,
    )
