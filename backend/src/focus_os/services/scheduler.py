"""Pure-Python 5-field cron evaluator and idempotent async ritual scheduler."""

from __future__ import annotations

import asyncio
import calendar
import contextlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import WorkflowRunOut

logger = logging.getLogger(__name__)

_MAX_LOOKAHEAD_YEARS = 4
_MAX_AUTO_RETRIES = 2


@dataclass(frozen=True)
class _ParsedCron:
    minutes: frozenset[int]
    hours: frozenset[int]
    doms: frozenset[int]
    months: frozenset[int]
    dows: frozenset[int]
    dom_restricted: bool
    dow_restricted: bool

    def matches(self, dt: datetime) -> bool:
        if (
            dt.month not in self.months
            or dt.hour not in self.hours
            or dt.minute not in self.minutes
        ):
            return False
        cron_dow = (dt.weekday() + 1) % 7  # Python Mon=0..Sun=6 -> Cron Sun=0..Sat=6
        dom_ok = dt.day in self.doms
        dow_ok = cron_dow in self.dows
        if self.dom_restricted and self.dow_restricted:
            return dom_ok or dow_ok
        return dom_ok and dow_ok


def _parse_int(token: str, min_val: int, max_val: int, *, allow_seven_as_zero: bool) -> int:
    if not token.isdigit():
        raise ValueError(f"Invalid cron value '{token}'")
    val = int(token)
    if allow_seven_as_zero and val == 7:
        val = 0
    if val < min_val or val > max_val:
        upper = 7 if allow_seven_as_zero else max_val
        raise ValueError(f"Cron value {token} out of range [{min_val}..{upper}]")
    return val


def _parse_field(
    field: str,
    min_val: int,
    max_val: int,
    *,
    allow_seven_as_zero: bool = False,
) -> tuple[frozenset[int], bool]:
    raw = field.strip()
    if not raw:
        raise ValueError("Empty cron field")

    is_restricted = raw != "*"
    values: set[int] = set()

    for part in raw.split(","):
        item = part.strip()
        if not item:
            raise ValueError(f"Empty token in cron field '{field}'")

        step = 1
        if "/" in item:
            pieces = item.split("/")
            if len(pieces) != 2 or not pieces[1].isdigit():
                raise ValueError(f"Invalid cron step in '{item}'")
            base, step_str = pieces
            step = int(step_str)
            if step <= 0:
                raise ValueError(f"Cron step must be positive in '{item}'")
        else:
            base = item

        if base == "*":
            start, end = min_val, max_val
            values.update(range(start, end + 1, step))
        elif "-" in base:
            bounds = base.split("-")
            if len(bounds) != 2:
                raise ValueError(f"Invalid cron range '{base}'")
            raw_start = bounds[0].strip()
            raw_end = bounds[1].strip()
            if not raw_start.isdigit() or not raw_end.isdigit():
                raise ValueError(f"Invalid cron range bounds in '{base}'")
            start_i = int(raw_start)
            end_i = int(raw_end)
            upper = 7 if allow_seven_as_zero else max_val
            if start_i < min_val or end_i > upper or start_i > end_i:
                raise ValueError(f"Cron range '{base}' out of bounds [{min_val}..{upper}]")
            for num in range(start_i, end_i + 1, step):
                values.add(0 if (allow_seven_as_zero and num == 7) else num)
        else:
            val = _parse_int(base, min_val, max_val, allow_seven_as_zero=allow_seven_as_zero)
            if "/" in item:
                values.update(range(val, max_val + 1, step))
            else:
                values.add(val)

    if not values:
        raise ValueError(f"Cron field '{field}' matched no values")
    return frozenset(values), is_restricted


def _parse_cron(expr: str) -> _ParsedCron:
    fields = expr.strip().split()
    if len(fields) != 5:
        raise ValueError(
            f"Expected 5-field cron expression (minute hour dom month dow), got '{expr}'"
        )
    minutes, _ = _parse_field(fields[0], 0, 59)
    hours, _ = _parse_field(fields[1], 0, 23)
    doms, dom_restricted = _parse_field(fields[2], 1, 31)
    months, _ = _parse_field(fields[3], 1, 12)
    dows, dow_restricted = _parse_field(fields[4], 0, 6, allow_seven_as_zero=True)
    return _ParsedCron(
        minutes=minutes,
        hours=hours,
        doms=doms,
        months=months,
        dows=dows,
        dom_restricted=dom_restricted,
        dow_restricted=dow_restricted,
    )


def validate_cron_expr(expr: str) -> None:
    """Validate a standard 5-field cron expression; raises ValueError if invalid."""
    _parse_cron(expr)


def _to_utc_minute(dt: datetime) -> datetime:
    utc_dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return utc_dt.replace(second=0, microsecond=0)


def compute_next_run(expr: str, after: datetime) -> datetime:
    """Return the next UTC datetime strictly after `after` matching `expr`."""
    parsed = _parse_cron(expr)
    start = _to_utc_minute(after) + timedelta(minutes=1)
    limit_year = start.year + _MAX_LOOKAHEAD_YEARS + 1
    candidate = start

    while candidate.year <= limit_year:
        if candidate.month not in parsed.months:
            if candidate.month == 12:
                candidate = candidate.replace(
                    year=candidate.year + 1, month=1, day=1, hour=0, minute=0
                )
            else:
                candidate = candidate.replace(month=candidate.month + 1, day=1, hour=0, minute=0)
            continue

        cron_dow = (candidate.weekday() + 1) % 7
        dom_ok = candidate.day in parsed.doms
        dow_ok = cron_dow in parsed.dows
        day_ok = (dom_ok or dow_ok) if (parsed.dom_restricted and parsed.dow_restricted) else (
            dom_ok and dow_ok
        )
        if not day_ok:
            days_in_month = calendar.monthrange(candidate.year, candidate.month)[1]
            if candidate.day >= days_in_month:
                if candidate.month == 12:
                    candidate = candidate.replace(
                        year=candidate.year + 1, month=1, day=1, hour=0, minute=0
                    )
                else:
                    candidate = candidate.replace(
                        month=candidate.month + 1, day=1, hour=0, minute=0
                    )
            else:
                candidate = candidate.replace(day=candidate.day + 1, hour=0, minute=0)
            continue

        if candidate.hour not in parsed.hours:
            candidate = (candidate + timedelta(hours=1)).replace(minute=0)
            continue

        if candidate.minute not in parsed.minutes:
            candidate += timedelta(minutes=1)
            continue

        return candidate

    raise ValueError(f"Cron expression '{expr}' did not match within {_MAX_LOOKAHEAD_YEARS} years")


def most_recent_due_slot(
    expr: str,
    now: datetime,
    catchup_window_minutes: int,
) -> datetime | None:
    """Scan backwards up to `catchup_window_minutes` to find the latest due UTC cron slot."""
    parsed = _parse_cron(expr)
    current = _to_utc_minute(now)
    window = max(0, catchup_window_minutes)
    for offset in range(window + 1):
        candidate = current - timedelta(minutes=offset)
        if parsed.matches(candidate):
            return candidate
    return None


class RitualScheduler:
    """Background asyncio scheduler with missed-run catch-up and slot-level idempotency."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self._task: asyncio.Task[None] | None = None
        self._stopping = False

    def start(self) -> None:
        """Start the background polling loop if not already running."""
        if self._task is not None and not self._task.done():
            return
        from focus_os.services.rituals import ensure_default_schedules

        ensure_default_schedules(self.db)
        self._stopping = False
        self._task = asyncio.create_task(self._loop(), name="focus-os-ritual-scheduler")

    async def stop(self) -> None:
        """Stop the background polling loop cleanly."""
        self._stopping = True
        task = self._task
        self._task = None
        if task is None:
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    async def _loop(self) -> None:
        poll_seconds = max(1.0, float(self.settings.scheduler_poll_seconds))
        while not self._stopping:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("RitualScheduler tick encountered an unexpected error")
            await asyncio.sleep(poll_seconds)

    async def tick(self, now: datetime | None = None) -> list[WorkflowRunOut]:
        """Run one deterministic scheduler tick; guaranteed never to double-fire a slot."""
        from focus_os.services.rituals import ensure_default_schedules, execute_ritual

        current = _to_utc_minute(now) if now is not None else _to_utc_minute(datetime.now(UTC))
        current_iso = current.strftime("%Y-%m-%dT%H:%M:%SZ")
        ensure_default_schedules(self.db, now=current)

        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT workflow_name, cron_expr, catchup_window_minutes, last_slot_key, next_run_at
                FROM ritual_schedules
                WHERE enabled = 1
                ORDER BY workflow_name ASC
                """
            ).fetchall()

        runs: list[WorkflowRunOut] = []
        for row in rows:
            workflow_name = str(row["workflow_name"])
            cron_expr = str(row["cron_expr"])
            catchup_minutes = int(row["catchup_window_minutes"])
            last_slot_key = str(row["last_slot_key"]) if row["last_slot_key"] is not None else None

            try:
                slot = most_recent_due_slot(cron_expr, current, catchup_minutes)
                next_run_iso = compute_next_run(cron_expr, current).strftime("%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                logger.warning(
                    "Skipping ritual '%s' with invalid cron '%s'",
                    workflow_name,
                    cron_expr,
                )
                continue

            if slot is None:
                if row["next_run_at"] is None:
                    with self.db.connect() as conn:
                        conn.execute(
                            "UPDATE ritual_schedules SET next_run_at = ?, updated_at = ? "
                            "WHERE workflow_name = ?",
                            (next_run_iso, current_iso, workflow_name),
                        )
                continue

            slot_key = slot.strftime("%Y-%m-%dT%H:%M")
            if slot_key == last_slot_key:
                continue

            # Atomically claim the slot before invoking the ritual so overlapping ticks cannot
            # double-execute the same scheduled occurrence.
            with self.db.connect() as conn:
                cursor = conn.execute(
                    """
                    UPDATE ritual_schedules
                    SET last_slot_key = ?, next_run_at = ?, updated_at = ?
                    WHERE workflow_name = ?
                      AND (last_slot_key IS NULL OR last_slot_key != ?)
                    """,
                    (slot_key, next_run_iso, current_iso, workflow_name, slot_key),
                )
                if cursor.rowcount == 0:
                    continue

            run = execute_ritual(
                self.db,
                self.settings,
                workflow_name,
                trigger_source="scheduler",
                attempt=1,
            )
            retries = 0
            while run.status == "failed" and retries < _MAX_AUTO_RETRIES:
                retries += 1
                run = execute_ritual(
                    self.db,
                    self.settings,
                    workflow_name,
                    trigger_source="scheduler",
                    attempt=retries + 1,
                )
            runs.append(run)

        return runs
