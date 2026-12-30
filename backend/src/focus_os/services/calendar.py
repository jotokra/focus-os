"""Calendar cache sync, RFC 5545 ICS parsing, and local/n8n workflow triggers."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    CalendarEventIn,
    CalendarEventOut,
    CalendarSyncRequest,
    WorkflowRunOut,
    WorkflowTriggerRequest,
)
from focus_os.services.vault import VaultService

_DURATION_RE = re.compile(
    r"^(?P<sign>-)?P(?:(?P<weeks>\d+)W)?(?:(?P<days>\d+)D)?"
    r"(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_to_event_out(row: Any) -> CalendarEventOut:
    return CalendarEventOut(
        id=str(row["id"]),
        title=str(row["title"]),
        start_at=str(row["start_at"]),
        end_at=str(row["end_at"]),
        all_day=bool(row["all_day"]),
        location=str(row["location"]),
        source=str(row["source"]),
        notes=str(row["notes"]),
        updated_at=str(row["updated_at"]),
    )


def _unescape_ics_text(value: str) -> str:
    out: list[str] = []
    i = 0
    n = len(value)
    while i < n:
        ch = value[i]
        if ch == "\\" and i + 1 < n:
            nxt = value[i + 1]
            if nxt in ("n", "N"):
                out.append("\n")
            elif nxt in (",", ";", "\\"):
                out.append(nxt)
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out).strip()


def _unfold_ics_lines(ics_text: str) -> list[str]:
    """Unfold RFC 5545 folded lines (CRLF/LF followed by space or tab)."""
    raw_lines = ics_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    unfolded: list[str] = []
    for line in raw_lines:
        if line.startswith((" ", "\t")) and unfolded:
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    return unfolded


def _parse_ics_params(header: str) -> tuple[str, dict[str, str]]:
    parts = header.split(";")
    name = parts[0].strip().upper()
    params: dict[str, str] = {}
    for raw_param in parts[1:]:
        if "=" in raw_param:
            k, v = raw_param.split("=", 1)
            params[k.strip().upper()] = v.strip().strip('"')
    return name, params


def _parse_ics_dt(raw_val: str, params: dict[str, str]) -> tuple[datetime, bool]:
    val = raw_val.strip()
    is_date = params.get("VALUE", "").upper() == "DATE" or (len(val) == 8 and val.isdigit())
    if is_date:
        dt = datetime.strptime(val[:8], "%Y%m%d").replace(tzinfo=UTC)
        return dt, True

    if val.endswith("Z"):
        fmt = "%Y%m%dT%H%M%SZ" if len(val) == 16 else "%Y%m%dT%H%MZ"
        return datetime.strptime(val, fmt).replace(tzinfo=UTC), False

    if len(val) >= 15:
        naive = datetime.strptime(val[:15], "%Y%m%dT%H%M%S")
    else:
        naive = datetime.strptime(val[:13], "%Y%m%dT%H%M")
    tzid = params.get("TZID")
    if tzid:
        try:
            return naive.replace(tzinfo=ZoneInfo(tzid)).astimezone(UTC), False
        except ZoneInfoNotFoundError:
            pass
    return naive.replace(tzinfo=UTC), False


def _parse_ics_duration(raw_val: str) -> timedelta | None:
    match = _DURATION_RE.match(raw_val.strip())
    if not match:
        return None
    sign = -1 if match.group("sign") else 1
    delta = timedelta(
        weeks=int(match.group("weeks") or 0),
        days=int(match.group("days") or 0),
        hours=int(match.group("hours") or 0),
        minutes=int(match.group("minutes") or 0),
        seconds=int(match.group("seconds") or 0),
    )
    return sign * delta


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ics_events(ics_text: str) -> list[CalendarEventIn]:
    """Parse RFC 5545 VEVENT blocks (handling folded lines) into CalendarEventIn objects."""
    lines = _unfold_ics_lines(ics_text)
    events: list[CalendarEventIn] = []
    current: dict[str, tuple[dict[str, str], str]] | None = None

    for line in lines:
        if not line.strip():
            continue
        upper = line.strip().upper()
        if upper == "BEGIN:VEVENT":
            current = {}
            continue
        if upper == "END:VEVENT":
            if current is not None:
                event = _build_event_from_props(current)
                if event is not None:
                    events.append(event)
            current = None
            continue
        if current is None or ":" not in line:
            continue
        header, value = line.split(":", 1)
        name, params = _parse_ics_params(header)
        current[name] = (params, value)

    return events


def _build_event_from_props(
    props: dict[str, tuple[dict[str, str], str]],
) -> CalendarEventIn | None:
    if "DTSTART" not in props or "SUMMARY" not in props:
        return None

    start_params, start_val = props["DTSTART"]
    try:
        start_dt, all_day = _parse_ics_dt(start_val, start_params)
    except ValueError:
        return None

    if "DTEND" in props:
        end_params, end_val = props["DTEND"]
        try:
            end_dt, _ = _parse_ics_dt(end_val, end_params)
        except ValueError:
            end_dt = start_dt + (timedelta(days=1) if all_day else timedelta(hours=1))
    elif "DURATION" in props:
        delta = _parse_ics_duration(props["DURATION"][1])
        end_dt = start_dt + (delta if delta is not None else timedelta(hours=1))
    else:
        end_dt = start_dt + (timedelta(days=1) if all_day else timedelta(hours=1))

    summary = _unescape_ics_text(props["SUMMARY"][1])
    if not summary:
        return None
    title = summary[:240]
    uid = _unescape_ics_text(props["UID"][1]) if "UID" in props else ""
    location = _unescape_ics_text(props["LOCATION"][1]) if "LOCATION" in props else ""
    description = _unescape_ics_text(props["DESCRIPTION"][1]) if "DESCRIPTION" in props else ""

    event_id = f"ics-{uid}" if uid else None
    return CalendarEventIn(
        id=event_id,
        title=title,
        start_at=_format_utc(start_dt),
        end_at=_format_utc(end_dt),
        all_day=all_day,
        location=location,
        source="ics",
        notes=description,
    )


def _deterministic_event_id(event: CalendarEventIn) -> str:
    if event.id and event.id.strip():
        return event.id.strip()
    digest = hashlib.sha256(
        f"{event.source}|{event.title}|{event.start_at}".encode()
    ).hexdigest()[:16]
    return f"evt-{digest}"


class CalendarService:
    """Manages cached calendar events, ICS ingestion, and local/n8n workflow triggers."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def list_events(self, target_date: str | None = None, days: int = 2) -> list[CalendarEventOut]:
        """List calendar events ordered by start_at ASC, optionally filtered to a date window."""
        window_days = max(1, min(days, 60))
        with self.db.connect() as conn:
            if target_date:
                parsed_date = date.fromisoformat(target_date)
                window_start = f"{parsed_date.isoformat()}T00:00:00Z"
                window_end = f"{(parsed_date + timedelta(days=window_days)).isoformat()}T00:00:00Z"
                rows = conn.execute(
                    """
                    SELECT id, title, start_at, end_at, all_day, location, source, notes, updated_at
                    FROM calendar_cache
                    WHERE start_at < ? AND (end_at > ? OR start_at >= ?)
                    ORDER BY start_at ASC, title ASC
                    """,
                    (window_end, window_start, window_start),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, title, start_at, end_at, all_day, location, source, notes, updated_at
                    FROM calendar_cache
                    ORDER BY start_at ASC, title ASC
                    """
                ).fetchall()
        return [_row_to_event_out(r) for r in rows]

    def sync_events(self, req: CalendarSyncRequest) -> tuple[int, list[CalendarEventOut]]:
        """Upsert calendar events into calendar_cache, optionally clearing replace_source first."""
        now = _utc_now()
        synced: list[CalendarEventOut] = []

        with self.db.connect() as conn:
            if req.replace_source:
                conn.execute("DELETE FROM calendar_cache WHERE source = ?", (req.replace_source,))

            for ev in req.events:
                ev_id = _deterministic_event_id(ev)
                conn.execute(
                    """
                    INSERT INTO calendar_cache (
                        id, title, start_at, end_at, all_day, location, source, notes, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        start_at = excluded.start_at,
                        end_at = excluded.end_at,
                        all_day = excluded.all_day,
                        location = excluded.location,
                        source = excluded.source,
                        notes = excluded.notes,
                        updated_at = excluded.updated_at
                    """,
                    (
                        ev_id,
                        ev.title,
                        ev.start_at,
                        ev.end_at,
                        int(ev.all_day),
                        ev.location,
                        ev.source,
                        ev.notes,
                        now,
                    ),
                )
                synced.append(
                    CalendarEventOut(
                        id=ev_id,
                        title=ev.title,
                        start_at=ev.start_at,
                        end_at=ev.end_at,
                        all_day=ev.all_day,
                        location=ev.location,
                        source=ev.source,
                        notes=ev.notes,
                        updated_at=now,
                    )
                )

        synced.sort(key=lambda e: (e.start_at, e.title))
        return len(synced), synced

    def sync_ics(
        self,
        *,
        ics_text: str | None = None,
        url: str | None = None,
        replace_source: str | None = "ics",
    ) -> tuple[int, list[CalendarEventOut]]:
        """Parse and sync events from raw ICS text, URL, or settings.calendar_ics_url."""
        raw_ics = ics_text
        if raw_ics is None or not raw_ics.strip():
            target_url = url or self.settings.calendar_ics_url
            if not target_url:
                raise ValueError("No ICS text or calendar URL configured.")
            resp = httpx.get(target_url, timeout=15.0, follow_redirects=True)
            resp.raise_for_status()
            raw_ics = resp.text

        events = parse_ics_events(raw_ics)
        return self.sync_events(CalendarSyncRequest(events=events, replace_source=replace_source))

    def trigger_workflow(
        self,
        req: WorkflowTriggerRequest,
        *,
        trigger_source: str = "api",
    ) -> WorkflowRunOut:
        """Record and execute a built-in local workflow or forward to an n8n webhook."""
        run_id = f"wf-{uuid.uuid4().hex[:12]}"
        started_at = _utc_now()
        name = req.workflow_name.strip()
        params = req.params or {}

        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO workflow_runs (
                    id, workflow_name, trigger_source, status, params_json, result_json, started_at
                ) VALUES (?, ?, ?, 'running', ?, '{}', ?)
                """,
                (run_id, name, trigger_source, json.dumps(params, ensure_ascii=False), started_at),
            )

        status = "completed"
        result: dict[str, Any] = {}

        if name == "reindex_vault":
            stats = VaultService(self.db, self.settings).reindex()
            result = stats.model_dump()
        elif name == "sync_calendar_ics":
            try:
                ics_text_param = params.get("ics_text")
                url_param = params.get("url")
                count, events = self.sync_ics(
                    ics_text=ics_text_param if isinstance(ics_text_param, str) else None,
                    url=url_param if isinstance(url_param, str) else None,
                )
                result = {"synced": count, "event_ids": [e.id for e in events]}
            except (httpx.HTTPError, ValueError) as exc:
                status = "failed"
                result = {"error": str(exc)}
        else:
            webhook_url = f"{self.settings.n8n_base_url.rstrip('/')}/webhook/{name}"
            headers: dict[str, str] = {}
            if self.settings.n8n_webhook_secret:
                headers["X-Focus-Webhook-Secret"] = self.settings.n8n_webhook_secret
            try:
                resp = httpx.post(
                    webhook_url,
                    json={"workflow_name": name, "params": params, "run_id": run_id},
                    headers=headers,
                    timeout=self.settings.llm_timeout_seconds,
                )
                resp.raise_for_status()
                try:
                    parsed = resp.json()
                    result = parsed if isinstance(parsed, dict) else {"response": parsed}
                except ValueError:
                    result = {"status_code": resp.status_code, "body": resp.text[:500]}
            except httpx.HTTPError as exc:
                status = "failed"
                result = {"error": str(exc), "webhook_url": webhook_url}

        finished_at = _utc_now()
        with self.db.connect() as conn:
            conn.execute(
                """
                UPDATE workflow_runs
                SET status = ?, result_json = ?, finished_at = ?
                WHERE id = ?
                """,
                (status, json.dumps(result, ensure_ascii=False), finished_at, run_id),
            )

        return WorkflowRunOut(
            id=run_id,
            workflow_name=name,
            trigger_source=trigger_source,
            status=status,
            params=params,
            result=result,
            started_at=started_at,
            finished_at=finished_at,
        )
